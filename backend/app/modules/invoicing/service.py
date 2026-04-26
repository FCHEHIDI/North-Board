"""Invoicing service layer — business logic for invoice lifecycle."""
import logging
from datetime import date, datetime, UTC
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.events.bus import DomainEvent, EventBus
from app.modules.invoicing.models import (
    Invoice,
    InvoiceLine,
    InvoicePayment,
    InvoiceStatus,
    InvoiceType,
    Province,
)
from app.modules.invoicing.schemas import (
    AgingBucket,
    AgingReport,
    InvoiceCreate,
    InvoiceListItem,
    InvoiceUpdate,
    PaymentCreate,
)
from app.modules.tax.engine import Province as TaxProvince, calculate_tax

logger = logging.getLogger(__name__)


class InvoiceNotFoundError(Exception):
    """Raised when an invoice cannot be found for the given tenant."""
    pass


class InvoiceStateError(Exception):
    """Raised when an operation is invalid for the current invoice state."""
    pass


class InvoiceService:
    """Business logic for invoice lifecycle management.

    All operations are scoped to a tenant_id — no cross-tenant data access possible.
    """

    def __init__(self, db: AsyncSession, event_bus: EventBus, tenant_id: str) -> None:
        """Initialize the service with a DB session and tenant context.

        Args:
            db: Async SQLAlchemy session.
            event_bus: Application event bus for domain events.
            tenant_id: Current tenant UUID string.
        """
        self._db = db
        self._bus = event_bus
        self._tenant_id = UUID(tenant_id)

    # ── Create ────────────────────────────────────────────────────────────────

    async def create_invoice(
        self, data: InvoiceCreate, user_id: str | None = None
    ) -> Invoice:
        """Create a new invoice with auto-calculated taxes.

        Taxes are computed and snapshotted at creation time — the rate used
        is stored in tax_snapshot for CRA audit immutability.

        Args:
            data: Validated invoice creation payload.
            user_id: UUID of the user creating the invoice.

        Returns:
            Persisted Invoice ORM instance with lines loaded.

        Raises:
            ValueError: If line calculation fails.
        """
        # Compute subtotal from lines
        subtotal = Decimal("0")
        for line in data.lines:
            subtotal += line.line_total

        # Calculate taxes via the Tax Engine
        tax_province = TaxProvince(data.province.value)
        breakdown = calculate_tax(subtotal, tax_province)

        # Snapshot tax rates for audit immutability
        from app.modules.tax.engine import _TAX_RATES
        rates = _TAX_RATES.get(tax_province, {})
        tax_snapshot = {
            "province": data.province.value,
            "rates": {k.value: str(v) for k, v in rates.items()},
            "calculated_at": datetime.now(UTC).isoformat(),
        }

        invoice = Invoice(
            id=uuid4(),
            tenant_id=self._tenant_id,
            invoice_number=data.invoice_number,
            invoice_type=data.invoice_type,
            status=InvoiceStatus.DRAFT,
            province=data.province,
            counterparty_name=data.counterparty_name,
            counterparty_email=data.counterparty_email,
            counterparty_address=data.counterparty_address,
            counterparty_tax_number=data.counterparty_tax_number,
            issue_date=data.issue_date,
            due_date=data.due_date,
            subtotal=breakdown.subtotal,
            gst_amount=breakdown.gst_amount,
            qst_amount=breakdown.qst_amount,
            hst_amount=breakdown.hst_amount,
            total_tax=breakdown.total_tax,
            total_amount=breakdown.total,
            amount_paid=Decimal("0"),
            currency=data.currency,
            tax_snapshot=tax_snapshot,
            notes=data.notes,
            internal_notes=data.internal_notes,
            created_by=UUID(user_id) if user_id else None,
        )

        # Build line items
        for i, line_data in enumerate(data.lines):
            invoice.lines.append(
                InvoiceLine(
                    id=uuid4(),
                    description=line_data.description,
                    quantity=line_data.quantity,
                    unit_price=line_data.unit_price,
                    line_total=line_data.line_total,
                    tax_code=line_data.tax_code,
                    sort_order=line_data.sort_order or i,
                )
            )

        self._db.add(invoice)
        await self._db.flush()

        await self._bus.publish(DomainEvent(
            event_type="invoice.created",
            tenant_id=str(self._tenant_id),
            payload={
                "invoice_id": str(invoice.id),
                "invoice_number": invoice.invoice_number,
                "invoice_type": invoice.invoice_type.value,
                "total_amount": str(invoice.total_amount),
                "province": invoice.province.value,
            },
        ))

        logger.info(
            "Invoice created: id=%s number=%s tenant=%s total=%s",
            invoice.id, invoice.invoice_number, self._tenant_id, invoice.total_amount,
        )
        return invoice

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_invoice(self, invoice_id: UUID) -> Invoice:
        """Fetch a single invoice with lines and payments.

        Args:
            invoice_id: Invoice UUID.

        Returns:
            Invoice ORM instance.

        Raises:
            InvoiceNotFoundError: If invoice not found for this tenant.
        """
        stmt = (
            select(Invoice)
            .where(Invoice.id == invoice_id, Invoice.tenant_id == self._tenant_id)
            .options(selectinload(Invoice.lines), selectinload(Invoice.payments))
        )
        result = await self._db.execute(stmt)
        invoice = result.scalar_one_or_none()
        if invoice is None:
            raise InvoiceNotFoundError(f"Invoice {invoice_id} not found")
        return invoice

    async def list_invoices(
        self,
        invoice_type: InvoiceType | None = None,
        status: InvoiceStatus | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Invoice], int]:
        """List invoices for the tenant with optional filters and pagination.

        Args:
            invoice_type: Filter by AR or AP.
            status: Filter by invoice status.
            page: 1-based page number.
            page_size: Items per page (max 100).

        Returns:
            Tuple of (invoice list, total count).
        """
        page_size = min(page_size, 100)
        offset = (page - 1) * page_size

        base = select(Invoice).where(Invoice.tenant_id == self._tenant_id)
        count_stmt = select(func.count()).select_from(Invoice).where(Invoice.tenant_id == self._tenant_id)

        if invoice_type:
            base = base.where(Invoice.invoice_type == invoice_type)
            count_stmt = count_stmt.where(Invoice.invoice_type == invoice_type)
        if status:
            base = base.where(Invoice.status == status)
            count_stmt = count_stmt.where(Invoice.status == status)

        base = base.order_by(Invoice.issue_date.desc()).offset(offset).limit(page_size)

        total_result = await self._db.execute(count_stmt)
        total = total_result.scalar_one()

        result = await self._db.execute(base)
        invoices = list(result.scalars().all())

        return invoices, total

    # ── Update ────────────────────────────────────────────────────────────────

    async def update_invoice(self, invoice_id: UUID, data: InvoiceUpdate) -> Invoice:
        """Update mutable fields on a DRAFT invoice.

        Args:
            invoice_id: Invoice UUID.
            data: Partial update payload.

        Returns:
            Updated Invoice.

        Raises:
            InvoiceNotFoundError: If not found.
            InvoiceStateError: If invoice is not in DRAFT status.
        """
        invoice = await self.get_invoice(invoice_id)
        if invoice.status != InvoiceStatus.DRAFT:
            raise InvoiceStateError(
                f"Only DRAFT invoices can be edited. Current status: {invoice.status.value}"
            )

        for field, value in data.model_dump(exclude_none=True).items():
            setattr(invoice, field, value)

        await self._db.flush()
        return invoice

    async def send_invoice(self, invoice_id: UUID) -> Invoice:
        """Mark invoice as SENT (transitions from DRAFT only).

        Args:
            invoice_id: Invoice UUID.

        Returns:
            Updated Invoice.

        Raises:
            InvoiceStateError: If not in DRAFT status.
        """
        invoice = await self.get_invoice(invoice_id)
        if invoice.status != InvoiceStatus.DRAFT:
            raise InvoiceStateError(f"Cannot send invoice with status: {invoice.status.value}")

        invoice.status = InvoiceStatus.SENT
        await self._db.flush()

        await self._bus.publish(DomainEvent(
            event_type="invoice.sent",
            tenant_id=str(self._tenant_id),
            payload={"invoice_id": str(invoice_id), "invoice_number": invoice.invoice_number},
        ))
        return invoice

    async def cancel_invoice(self, invoice_id: UUID) -> Invoice:
        """Cancel an invoice (cannot cancel PAID invoices).

        Args:
            invoice_id: Invoice UUID.

        Returns:
            Updated Invoice.

        Raises:
            InvoiceStateError: If already paid or cancelled.
        """
        invoice = await self.get_invoice(invoice_id)
        if invoice.status in (InvoiceStatus.PAID, InvoiceStatus.CANCELLED):
            raise InvoiceStateError(f"Cannot cancel invoice with status: {invoice.status.value}")

        invoice.status = InvoiceStatus.CANCELLED
        await self._db.flush()

        await self._bus.publish(DomainEvent(
            event_type="invoice.cancelled",
            tenant_id=str(self._tenant_id),
            payload={"invoice_id": str(invoice_id)},
        ))
        return invoice

    # ── Payments ──────────────────────────────────────────────────────────────

    async def record_payment(
        self, invoice_id: UUID, data: PaymentCreate, user_id: str | None = None
    ) -> InvoicePayment:
        """Record a partial or full payment on an invoice.

        Automatically updates invoice status:
          - PARTIALLY_PAID if balance_due > 0 after payment
          - PAID if balance_due == 0

        Args:
            invoice_id: Invoice UUID.
            data: Payment details.
            user_id: User recording the payment.

        Returns:
            Persisted InvoicePayment.

        Raises:
            InvoiceNotFoundError: If invoice not found.
            InvoiceStateError: If invoice is not payable.
            ValueError: If payment exceeds balance due.
        """
        invoice = await self.get_invoice(invoice_id)

        if invoice.status in (InvoiceStatus.CANCELLED, InvoiceStatus.CREDITED):
            raise InvoiceStateError(
                f"Cannot record payment on {invoice.status.value} invoice"
            )
        if invoice.status == InvoiceStatus.DRAFT:
            raise InvoiceStateError("Cannot record payment on DRAFT invoice — send it first")

        balance_due = invoice.balance_due
        if data.amount > balance_due:
            raise ValueError(
                f"Payment amount ({data.amount}) exceeds balance due ({balance_due})"
            )

        payment = InvoicePayment(
            id=uuid4(),
            invoice_id=invoice_id,
            amount=data.amount,
            payment_date=data.payment_date,
            payment_method=data.payment_method,
            reference=data.reference,
            notes=data.notes,
            recorded_by=UUID(user_id) if user_id else None,
        )
        self._db.add(payment)

        invoice.amount_paid += data.amount
        if invoice.amount_paid >= invoice.total_amount:
            invoice.status = InvoiceStatus.PAID
            invoice.paid_at = datetime.now(UTC)
        else:
            invoice.status = InvoiceStatus.PARTIALLY_PAID

        await self._db.flush()

        await self._bus.publish(DomainEvent(
            event_type="invoice.payment_recorded",
            tenant_id=str(self._tenant_id),
            payload={
                "invoice_id": str(invoice_id),
                "payment_id": str(payment.id),
                "amount": str(data.amount),
                "new_status": invoice.status.value,
            },
        ))
        return payment

    # ── Aging Report ─────────────────────────────────────────────────────────

    async def get_aging_report(self, invoice_type: InvoiceType) -> AgingReport:
        """Compute balance aging report (AR or AP) as of today.

        Buckets: current (0-30), 31-60, 61-90, 90+ days overdue.

        Args:
            invoice_type: RECEIVABLE or PAYABLE.

        Returns:
            AgingReport with bucketed outstanding amounts.
        """
        today = date.today()

        stmt = select(Invoice).where(
            Invoice.tenant_id == self._tenant_id,
            Invoice.invoice_type == invoice_type,
            Invoice.status.in_([
                InvoiceStatus.SENT,
                InvoiceStatus.PARTIALLY_PAID,
                InvoiceStatus.OVERDUE,
            ]),
        )
        result = await self._db.execute(stmt)
        invoices = list(result.scalars().all())

        buckets: dict[str, list[Decimal]] = {
            "current": [], "31_60": [], "61_90": [], "over_90": []
        }
        for inv in invoices:
            days_overdue = (today - inv.due_date).days
            balance = inv.balance_due
            if days_overdue <= 0:
                buckets["current"].append(balance)
            elif days_overdue <= 60:
                buckets["31_60"].append(balance)
            elif days_overdue <= 90:
                buckets["61_90"].append(balance)
            else:
                buckets["over_90"].append(balance)

        def _make_bucket(label: str, amounts: list[Decimal]) -> AgingBucket:
            return AgingBucket(
                label=label,
                count=len(amounts),
                total_amount=sum(amounts, Decimal("0")),
            )

        all_amounts = [inv.balance_due for inv in invoices]
        return AgingReport(
            invoice_type=invoice_type,
            as_of_date=today,
            current=_make_bucket("0-30 days", buckets["current"]),
            days_31_60=_make_bucket("31-60 days", buckets["31_60"]),
            days_61_90=_make_bucket("61-90 days", buckets["61_90"]),
            over_90=_make_bucket("90+ days", buckets["over_90"]),
            total_outstanding=sum(all_amounts, Decimal("0")),
        )

    async def mark_overdue(self) -> int:
        """Update SENT/PARTIALLY_PAID invoices past due date to OVERDUE.

        Intended to be called by a scheduled job (daily cron).

        Returns:
            Number of invoices updated.
        """
        today = date.today()
        stmt = (
            update(Invoice)
            .where(
                Invoice.tenant_id == self._tenant_id,
                Invoice.due_date < today,
                Invoice.status.in_([InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID]),
            )
            .values(status=InvoiceStatus.OVERDUE)
        )
        result = await self._db.execute(stmt)
        count = result.rowcount
        if count:
            logger.info("Marked %d invoices as OVERDUE for tenant %s", count, self._tenant_id)
        return count
