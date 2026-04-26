"""
Integration-style unit tests for InvoiceService.

Uses AsyncMock + MagicMock for the DB session and EventBus so no real
PostgreSQL connection is needed. Tests the full lifecycle:
    create → send → record_payment → PAID
Plus aging report aggregation logic.
"""
import pytest
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events.bus import DomainEvent, EventBus
from app.modules.invoicing.models import (
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    InvoiceType,
    Province,
)
from app.modules.invoicing.schemas import InvoiceCreate, InvoiceLineCreate, PaymentCreate
from app.modules.invoicing.service import (
    InvoiceNotFoundError,
    InvoiceService,
    InvoiceStateError,
)

TENANT_ID = str(uuid4())


# ── Helpers ────────────────────────────────────────────────────────────────────

def make_service(
    db: AsyncSession | None = None,
    bus: EventBus | None = None,
    tenant_id: str = TENANT_ID,
) -> InvoiceService:
    """Return an InvoiceService wired with mocks."""
    if db is None:
        db = AsyncMock(spec=AsyncSession)
        db.flush = AsyncMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
    if bus is None:
        bus = AsyncMock(spec=EventBus)
        bus.publish = AsyncMock()
    return InvoiceService(db=db, event_bus=bus, tenant_id=tenant_id)


def make_invoice_create(
    province: str = "QC",
    invoice_type: str = "receivable",
    subtotal: Decimal = Decimal("100.00"),
) -> InvoiceCreate:
    """Build a minimal InvoiceCreate payload."""
    return InvoiceCreate(
        invoice_number="INV-2024-0001",
        invoice_type=invoice_type,
        province=province,
        counterparty_name="Acme Inc.",
        issue_date=date(2024, 1, 1),
        due_date=date(2024, 1, 31),
        lines=[
            InvoiceLineCreate(
                description="Consulting services",
                quantity=Decimal("1"),
                unit_price=subtotal,
                line_total=subtotal,
                sort_order=0,
            )
        ],
        currency="CAD",
    )


def make_persisted_invoice(status: InvoiceStatus = InvoiceStatus.DRAFT) -> Invoice:
    """Return a minimal Invoice ORM instance (not DB-backed)."""
    invoice = Invoice(
        id=uuid4(),
        tenant_id=UUID(TENANT_ID),
        invoice_number="INV-2024-0001",
        invoice_type=InvoiceType.RECEIVABLE,
        status=status,
        province=Province.QC,
        counterparty_name="Acme Inc.",
        issue_date=date(2024, 1, 1),
        due_date=date(2024, 1, 31),
        currency="CAD",
        subtotal=Decimal("100.00"),
        gst_amount=Decimal("5.00"),
        qst_amount=Decimal("9.98"),
        hst_amount=Decimal("0.00"),
        total_tax=Decimal("14.98"),
        total_amount=Decimal("114.98"),
        amount_paid=Decimal("0.00"),
        tax_snapshot={
            "province": "QC",
            "rates": {"gst": "0.05", "qst": "0.09975"},
            "calculated_at": datetime.now(timezone.utc).isoformat(),
        },
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    invoice.lines = []
    invoice.payments = []
    return invoice


# ── Tax calculation in create_invoice ─────────────────────────────────────────

class TestCreateInvoiceTaxCalculation:
    """Tax engine is called and snapshot stored during creation."""

    @pytest.mark.asyncio
    async def test_qc_taxes_computed(self) -> None:
        svc = make_service()
        payload = make_invoice_create(province="QC", subtotal=Decimal("100.00"))

        captured: list[Invoice] = []

        def capture_add(obj: Invoice) -> None:
            captured.append(obj)

        svc._db.add = capture_add  # type: ignore[method-assign]

        with patch(
            "app.modules.invoicing.service.calculate_tax",
            wraps=__import__(
                "app.modules.tax.engine", fromlist=["calculate_tax"]
            ).calculate_tax,
        ):
            await svc.create_invoice(payload)

        assert len(captured) == 1
        inv = captured[0]
        assert inv.gst_amount == Decimal("5.00")
        assert inv.qst_amount == Decimal("9.98")
        assert inv.hst_amount is None
        assert inv.total_amount == Decimal("114.98")
        assert inv.tax_snapshot["province"] == "QC"

    @pytest.mark.asyncio
    async def test_on_taxes_computed(self) -> None:
        svc = make_service()
        payload = make_invoice_create(province="ON", subtotal=Decimal("100.00"))

        captured: list[Invoice] = []
        svc._db.add = lambda obj: captured.append(obj)  # type: ignore[method-assign]

        await svc.create_invoice(payload)

        inv = captured[0]
        assert inv.hst_amount == Decimal("13.00")
        assert inv.gst_amount is None
        assert inv.qst_amount is None
        assert inv.total_amount == Decimal("113.00")

    @pytest.mark.asyncio
    async def test_event_published_on_create(self) -> None:
        bus = AsyncMock(spec=EventBus)
        bus.publish = AsyncMock()
        svc = make_service(bus=bus)
        payload = make_invoice_create()

        svc._db.add = lambda _: None  # type: ignore[method-assign]

        await svc.create_invoice(payload)

        bus.publish.assert_awaited_once()
        event: DomainEvent = bus.publish.call_args[0][0]
        assert event.event_type == "invoice.created"
        assert event.tenant_id == TENANT_ID


# ── Invoice state transitions ──────────────────────────────────────────────────

class TestSendInvoice:
    """DRAFT → SENT transition."""

    @pytest.mark.asyncio
    async def test_send_draft_succeeds(self) -> None:
        inv = make_persisted_invoice(InvoiceStatus.DRAFT)
        svc = make_service()

        # Patch _get_invoice to return our mock invoice
        svc.get_invoice = AsyncMock(return_value=inv)  # type: ignore[method-assign]

        result = await svc.send_invoice(str(inv.id))

        assert result.status == InvoiceStatus.SENT

    @pytest.mark.asyncio
    async def test_send_already_sent_raises(self) -> None:
        inv = make_persisted_invoice(InvoiceStatus.SENT)
        svc = make_service()
        svc.get_invoice = AsyncMock(return_value=inv)  # type: ignore[method-assign]

        with pytest.raises(InvoiceStateError):
            await svc.send_invoice(str(inv.id))

    @pytest.mark.asyncio
    async def test_send_cancelled_raises(self) -> None:
        inv = make_persisted_invoice(InvoiceStatus.CANCELLED)
        svc = make_service()
        svc.get_invoice = AsyncMock(return_value=inv)  # type: ignore[method-assign]

        with pytest.raises(InvoiceStateError):
            await svc.send_invoice(str(inv.id))


# ── Payment recording ──────────────────────────────────────────────────────────

class TestRecordPayment:
    """Tests partial + full payment logic and status transitions."""

    def _make_sent_invoice(self, total: Decimal = Decimal("100.00")) -> Invoice:
        inv = make_persisted_invoice(InvoiceStatus.SENT)
        inv.total_amount = total
        inv.amount_paid = Decimal("0.00")
        return inv

    @pytest.mark.asyncio
    async def test_partial_payment_sets_partially_paid(self) -> None:
        inv = self._make_sent_invoice(Decimal("100.00"))
        svc = make_service()
        svc.get_invoice = AsyncMock(return_value=inv)  # type: ignore[method-assign]

        payment = PaymentCreate(
            amount=Decimal("50.00"),
            payment_date=date(2024, 1, 15),
        )
        result = await svc.record_payment(str(inv.id), payment)

        assert result.amount == Decimal("50.00")
        assert inv.status == InvoiceStatus.PARTIALLY_PAID
        assert inv.amount_paid == Decimal("50.00")

    @pytest.mark.asyncio
    async def test_full_payment_sets_paid(self) -> None:
        inv = self._make_sent_invoice(Decimal("100.00"))
        svc = make_service()
        svc.get_invoice = AsyncMock(return_value=inv)  # type: ignore[method-assign]

        payment = PaymentCreate(
            amount=Decimal("100.00"),
            payment_date=date(2024, 1, 15),
        )
        result = await svc.record_payment(str(inv.id), payment)

        assert result.amount == Decimal("100.00")
        assert inv.status == InvoiceStatus.PAID
        assert inv.amount_paid == Decimal("100.00")

    @pytest.mark.asyncio
    async def test_overpayment_raises(self) -> None:
        """Payment exceeding balance due raises ValueError."""
        inv = self._make_sent_invoice(Decimal("100.00"))
        svc = make_service()
        svc.get_invoice = AsyncMock(return_value=inv)  # type: ignore[method-assign]

        payment = PaymentCreate(
            amount=Decimal("150.00"),
            payment_date=date(2024, 1, 15),
        )
        with pytest.raises(ValueError, match="exceeds balance due"):
            await svc.record_payment(str(inv.id), payment)

    @pytest.mark.asyncio
    async def test_payment_on_draft_raises(self) -> None:
        inv = make_persisted_invoice(InvoiceStatus.DRAFT)
        svc = make_service()
        svc.get_invoice = AsyncMock(return_value=inv)  # type: ignore[method-assign]

        with pytest.raises(InvoiceStateError):
            await svc.record_payment(
                str(inv.id),
                PaymentCreate(amount=Decimal("50.00"), payment_date=date.today()),
            )

    @pytest.mark.asyncio
    async def test_payment_on_cancelled_raises(self) -> None:
        inv = make_persisted_invoice(InvoiceStatus.CANCELLED)
        svc = make_service()
        svc.get_invoice = AsyncMock(return_value=inv)  # type: ignore[method-assign]

        with pytest.raises(InvoiceStateError):
            await svc.record_payment(
                str(inv.id),
                PaymentCreate(amount=Decimal("50.00"), payment_date=date.today()),
            )
