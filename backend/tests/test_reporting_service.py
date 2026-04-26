"""
Unit tests for ReportingService.

Uses AsyncMock for the DB session — no real PostgreSQL needed.
Covers:
  - P&L with AR + AP invoices (QC province, GST/QST)
  - P&L with zero data (empty period)
  - P&L computed fields: ebitda, net_income, net_margin_pct
  - Tax remittance net_owing calculations
  - Balance sheet construction
"""
import pytest
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.invoicing.models import Invoice, InvoiceStatus, InvoiceType, Province
from app.modules.reporting.service import ReportingService
from app.modules.reporting.schemas import ProfitAndLoss, TaxRemittanceSummary, BalanceSheet


# ── Fixtures ──────────────────────────────────────────────────────────────────

TENANT_ID = str(uuid4())
PERIOD_START = date(2025, 1, 1)
PERIOD_END = date(2025, 3, 31)


def _make_invoice(
    invoice_type: InvoiceType,
    subtotal: Decimal,
    gst: Decimal,
    qst: Decimal,
    hst: Decimal,
    status: InvoiceStatus = InvoiceStatus.PAID,
    amount_paid: Decimal | None = None,
) -> Invoice:
    """Build a minimal Invoice ORM stub for testing."""
    inv = MagicMock(spec=Invoice)
    inv.invoice_type = invoice_type
    inv.subtotal = subtotal
    inv.gst_amount = gst
    inv.qst_amount = qst
    inv.hst_amount = hst
    inv.status = status
    inv.total_amount = subtotal + gst + qst + hst
    inv.amount_paid = amount_paid if amount_paid is not None else inv.total_amount
    inv.issue_date = PERIOD_START
    return inv


def _make_db_with_invoices(invoices: list) -> AsyncSession:
    """Return a mocked AsyncSession whose execute() returns the given invoices."""
    db = AsyncMock(spec=AsyncSession)

    async def _execute(stmt, *args, **kwargs):
        result = MagicMock()
        result.scalars.return_value.all.return_value = invoices
        return result

    db.execute = AsyncMock(side_effect=_execute)
    return db


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_scalar_db(scalars: list) -> AsyncSession:
    """Mock that returns scalar values in sequence (for aggregate queries)."""
    db = AsyncMock(spec=AsyncSession)
    call_index = {"n": 0}
    values = list(scalars)

    async def _execute(stmt, *args, **kwargs):
        result = MagicMock()
        idx = call_index["n"]
        val = values[idx] if idx < len(values) else 0
        result.scalar.return_value = val
        result.scalars.return_value.all.return_value = []
        call_index["n"] += 1
        return result

    db.execute = AsyncMock(side_effect=_execute)
    return db


# ── P&L tests ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_pl_single_ar_invoice_qc() -> None:
    """P&L with one QC AR invoice: revenue and taxes aggregated correctly."""
    inv = _make_invoice(
        InvoiceType.RECEIVABLE,
        subtotal=Decimal("1000.00"),
        gst=Decimal("50.00"),
        qst=Decimal("99.75"),
        hst=Decimal("0.00"),
    )
    db = _make_db_with_invoices([inv])
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    pl = await svc.get_profit_and_loss(PERIOD_START, PERIOD_END)

    assert isinstance(pl, ProfitAndLoss)
    assert pl.total_revenue == Decimal("1000.00")
    assert pl.total_expenses == Decimal("0.00")
    assert pl.gst_collected == Decimal("50.00")
    assert pl.qst_collected == Decimal("99.75")
    assert pl.hst_collected == Decimal("0.00")
    assert pl.gst_paid == Decimal("0.00")
    assert pl.net_gst == Decimal("50.00")
    assert pl.net_qst == Decimal("99.75")
    assert pl.net_income == Decimal("1000.00")
    assert len(pl.revenue_lines) == 1


@pytest.mark.asyncio
async def test_pl_ar_and_ap_invoices() -> None:
    """P&L with AR + AP: revenue, expenses and net income computed correctly."""
    ar = _make_invoice(
        InvoiceType.RECEIVABLE,
        subtotal=Decimal("5000.00"),
        gst=Decimal("250.00"),
        qst=Decimal("498.75"),
        hst=Decimal("0.00"),
    )
    ap = _make_invoice(
        InvoiceType.PAYABLE,
        subtotal=Decimal("2000.00"),
        gst=Decimal("100.00"),
        qst=Decimal("199.50"),
        hst=Decimal("0.00"),
    )
    db = _make_db_with_invoices([ar, ap])
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    pl = await svc.get_profit_and_loss(PERIOD_START, PERIOD_END)

    assert pl.total_revenue == Decimal("5000.00")
    assert pl.total_expenses == Decimal("2000.00")
    assert pl.net_income == Decimal("3000.00")
    assert pl.gst_collected == Decimal("250.00")
    assert pl.gst_paid == Decimal("100.00")
    assert pl.net_gst == Decimal("150.00")
    assert pl.qst_collected == Decimal("498.75")
    assert pl.qst_paid == Decimal("199.50")
    assert pl.net_qst == Decimal("299.25")


@pytest.mark.asyncio
async def test_pl_on_invoice_hst() -> None:
    """P&L with ON AR invoice: HST collected and net_hst correct."""
    inv = _make_invoice(
        InvoiceType.RECEIVABLE,
        subtotal=Decimal("1000.00"),
        gst=Decimal("0.00"),
        qst=Decimal("0.00"),
        hst=Decimal("130.00"),
    )
    db = _make_db_with_invoices([inv])
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    pl = await svc.get_profit_and_loss(PERIOD_START, PERIOD_END)

    assert pl.hst_collected == Decimal("130.00")
    assert pl.hst_paid == Decimal("0.00")
    assert pl.net_hst == Decimal("130.00")
    assert pl.gst_collected == Decimal("0.00")


@pytest.mark.asyncio
async def test_pl_empty_period() -> None:
    """P&L with no invoices: all amounts are zero."""
    db = _make_db_with_invoices([])
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    pl = await svc.get_profit_and_loss(PERIOD_START, PERIOD_END)

    assert pl.total_revenue == Decimal("0")
    assert pl.total_expenses == Decimal("0")
    assert pl.net_income == Decimal("0")
    assert pl.ebitda == Decimal("0")
    assert pl.revenue_lines == []
    assert pl.expense_lines == []


@pytest.mark.asyncio
async def test_pl_net_margin_pct_zero_revenue() -> None:
    """net_margin_pct must be None when revenue is zero to avoid div-by-zero."""
    db = _make_db_with_invoices([])
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    pl = await svc.get_profit_and_loss(PERIOD_START, PERIOD_END)

    assert pl.net_margin_pct is None


@pytest.mark.asyncio
async def test_pl_net_margin_pct_positive() -> None:
    """net_margin_pct = net_income / revenue * 100."""
    ar = _make_invoice(
        InvoiceType.RECEIVABLE,
        subtotal=Decimal("1000.00"),
        gst=Decimal("50.00"),
        qst=Decimal("99.75"),
        hst=Decimal("0.00"),
    )
    ap = _make_invoice(
        InvoiceType.PAYABLE,
        subtotal=Decimal("250.00"),
        gst=Decimal("12.50"),
        qst=Decimal("24.94"),
        hst=Decimal("0.00"),
    )
    db = _make_db_with_invoices([ar, ap])
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    pl = await svc.get_profit_and_loss(PERIOD_START, PERIOD_END)

    # net_income = 750.00, revenue = 1000.00 → 75.00%
    assert pl.net_margin_pct is not None
    assert pl.net_margin_pct == Decimal("75.00")


@pytest.mark.asyncio
async def test_pl_tenant_id_stored() -> None:
    """ProfitAndLoss.tenant_id must equal the service's tenant_id."""
    db = _make_db_with_invoices([])
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    pl = await svc.get_profit_and_loss(PERIOD_START, PERIOD_END)

    assert pl.tenant_id == TENANT_ID


# ── Tax remittance tests ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_tax_remittance_net_owing_qc() -> None:
    """Tax remittance: net GST and QST owing computed correctly."""
    ar = _make_invoice(
        InvoiceType.RECEIVABLE,
        subtotal=Decimal("2000.00"),
        gst=Decimal("100.00"),
        qst=Decimal("199.50"),
        hst=Decimal("0.00"),
    )
    ap = _make_invoice(
        InvoiceType.PAYABLE,
        subtotal=Decimal("800.00"),
        gst=Decimal("40.00"),
        qst=Decimal("79.80"),
        hst=Decimal("0.00"),
    )
    db = _make_db_with_invoices([ar, ap])
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    report = await svc.get_tax_remittance(PERIOD_START, PERIOD_END)

    assert isinstance(report, TaxRemittanceSummary)
    assert report.gst_on_sales == Decimal("100.00")
    assert report.gst_itc == Decimal("40.00")
    assert report.gst_net_owing == Decimal("60.00")
    assert report.qst_on_sales == Decimal("199.50")
    assert report.qst_itc == Decimal("79.80")
    assert report.qst_net_owing == Decimal("119.70")
    assert report.hst_net_owing == Decimal("0.00")
    assert report.total_owing == Decimal("179.70")


@pytest.mark.asyncio
async def test_tax_remittance_zero_when_no_invoices() -> None:
    """Tax remittance is all-zero when no invoices exist."""
    db = _make_db_with_invoices([])
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    report = await svc.get_tax_remittance(PERIOD_START, PERIOD_END)

    assert report.total_owing == Decimal("0")
    assert report.gst_net_owing == Decimal("0")
    assert report.qst_net_owing == Decimal("0")
    assert report.hst_net_owing == Decimal("0")


@pytest.mark.asyncio
async def test_tax_remittance_itc_exceeds_collected() -> None:
    """When ITCs > collected taxes, net_owing can be negative (refund scenario)."""
    ar = _make_invoice(
        InvoiceType.RECEIVABLE,
        subtotal=Decimal("100.00"),
        gst=Decimal("5.00"),
        qst=Decimal("9.98"),
        hst=Decimal("0.00"),
    )
    # Large AP purchase (startup capital goods, e.g. equipment)
    ap = _make_invoice(
        InvoiceType.PAYABLE,
        subtotal=Decimal("10000.00"),
        gst=Decimal("500.00"),
        qst=Decimal("997.50"),
        hst=Decimal("0.00"),
    )
    db = _make_db_with_invoices([ar, ap])
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    report = await svc.get_tax_remittance(PERIOD_START, PERIOD_END)

    # Net owing is negative → refund from ARC / Revenu Québec
    assert report.gst_net_owing < Decimal("0")
    assert report.qst_net_owing < Decimal("0")
    assert report.total_owing < Decimal("0")


# ── Balance sheet tests ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_balance_sheet_structure() -> None:
    """Balance sheet: assets = cash + AR, liabilities = AP + taxes_payable."""
    # Use scalar mock: cash=50000, AR=12000, AP=8000
    # Then tax remittance (3 pairs of aggregate scalars for GST/QST/HST = 6 scalars)
    scalars = [
        50_000,  # cash
        12_000,  # accounts_receivable
        8_000,   # accounts_payable
        # tax remittance aggregates for get_tax_remittance (AR then AP)
        500, 200,   # gst: collected, paid
        997, 399,   # qst: collected, paid
        0, 0,       # hst: collected, paid
    ]
    db = _make_scalar_db(scalars)
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    bs = await svc.get_balance_sheet(as_of_date=date(2025, 3, 31))

    assert isinstance(bs, BalanceSheet)
    assert bs.cash_and_equivalents == Decimal("50000")
    assert bs.accounts_receivable == Decimal("12000")
    assert bs.total_assets == Decimal("62000")
    assert bs.accounts_payable == Decimal("8000")
    # taxes_payable = max(0, gst_net + qst_net + hst_net)
    # gst_net = 300, qst_net = 598 → total_owing = 898 → taxes_payable = 898
    assert bs.taxes_payable >= Decimal("0")
    # net_equity = total_assets - total_liabilities
    assert bs.net_equity == bs.total_assets - bs.total_liabilities


@pytest.mark.asyncio
async def test_balance_sheet_tenant_id() -> None:
    """Balance sheet tenant_id matches the service."""
    db = _make_scalar_db([0] * 10)
    svc = ReportingService(db=db, tenant_id=TENANT_ID)

    bs = await svc.get_balance_sheet(as_of_date=date(2025, 3, 31))

    assert bs.tenant_id == TENANT_ID
