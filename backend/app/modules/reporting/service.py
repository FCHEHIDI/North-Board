"""Reporting service — builds P&L, balance sheet, and tax remittance reports.

Data sources:
- Revenue / expenses: invoices (paid or partially paid), subtotal (excl. taxes)
- Tax amounts:        invoice.gst_amount / qst_amount / hst_amount
- Cash:               sum of bank account current_balance (CAD accounts)
- AR/AP outstanding:  invoices with status in {SENT, PARTIALLY_PAID, OVERDUE}

All monetary aggregations use Decimal arithmetic.
"""
import logging
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.invoicing.models import Invoice, InvoiceStatus, InvoiceType
from app.modules.treasury.models import BankAccount
from app.modules.reporting.schemas import (
    BalanceSheet,
    LineItem,
    ProfitAndLoss,
    ReportPeriod,
    TaxRemittanceSummary,
)

logger = logging.getLogger(__name__)

_REVENUE_CATEGORIES = {
    "revenue_sales": "Ventes de produits",
    "revenue_services": "Ventes de services",
    "revenue_other": "Autres revenus",
}

_EXPENSE_CATEGORIES = {
    "expense_salaries": "Salaires et avantages sociaux",
    "expense_rent": "Loyer et charges locatives",
    "expense_marketing": "Marketing et publicité",
    "expense_it": "Technologie et logiciels",
    "expense_professional": "Services professionnels",
    "expense_travel": "Déplacements et repas",
    "expense_supplies": "Fournitures et matériaux",
    "expense_other": "Autres charges d'exploitation",
    "expense_interest": "Intérêts et frais financiers",
    "expense_depreciation": "Amortissements",
    "expense_taxes": "Impôts sur les bénéfices",
}

# Invoice statuses that count as "realised" revenue/expense
_REALISED_STATUSES = (
    InvoiceStatus.PAID,
    InvoiceStatus.PARTIALLY_PAID,
    InvoiceStatus.SENT,
    InvoiceStatus.OVERDUE,
)

# Outstanding AP/AR statuses
_OUTSTANDING_STATUSES = (
    InvoiceStatus.SENT,
    InvoiceStatus.PARTIALLY_PAID,
    InvoiceStatus.OVERDUE,
)


class ReportingService:
    """Builds financial statements from live invoice and treasury data.

    Args:
        db: Async SQLAlchemy session.
        tenant_id: Current tenant UUID string.
    """

    def __init__(self, db: AsyncSession, tenant_id: str) -> None:
        self._db = db
        self._tenant_id = UUID(tenant_id)

    # ── P&L ───────────────────────────────────────────────────────────────────

    async def get_profit_and_loss(
        self, start_date: date, end_date: date
    ) -> ProfitAndLoss:
        """Build the income statement for the given date range.

        Revenue and expenses are sourced from invoices with issue_date
        within [start_date, end_date] and a realised status.

        Args:
            start_date: First day of the reporting period (inclusive).
            end_date:   Last day of the reporting period (inclusive).

        Returns:
            Populated ProfitAndLoss schema.
        """
        period = ReportPeriod(start_date=start_date, end_date=end_date)

        # Fetch all realised invoices in the period
        stmt = select(Invoice).where(
            and_(
                Invoice.tenant_id == self._tenant_id,
                Invoice.issue_date >= start_date,
                Invoice.issue_date <= end_date,
                Invoice.status.in_([s.value for s in _REALISED_STATUSES]),
            )
        )
        result = await self._db.execute(stmt)
        invoices = list(result.scalars().all())

        # ── Aggregate by type ─────────────────────────────────────────────────
        # Revenue: AR invoices (receivable)
        ar = [inv for inv in invoices if inv.invoice_type == InvoiceType.RECEIVABLE]
        ap = [inv for inv in invoices if inv.invoice_type == InvoiceType.PAYABLE]

        total_revenue = sum((inv.subtotal for inv in ar), Decimal("0"))
        total_expenses = sum((inv.subtotal for inv in ap), Decimal("0"))

        # Tax totals
        gst_collected = sum((inv.gst_amount for inv in ar), Decimal("0"))
        qst_collected = sum((inv.qst_amount for inv in ar), Decimal("0"))
        hst_collected = sum((inv.hst_amount for inv in ar), Decimal("0"))
        gst_paid = sum((inv.gst_amount for inv in ap), Decimal("0"))
        qst_paid = sum((inv.qst_amount for inv in ap), Decimal("0"))
        hst_paid = sum((inv.hst_amount for inv in ap), Decimal("0"))

        # ── Build line items (grouped by counterparty_name as proxy) ─────────
        # For a real implementation these would group by GL account code.
        # Here we aggregate by invoice_type into a single summary line per direction.
        revenue_lines = self._build_revenue_lines(ar)
        expense_lines = self._build_expense_lines(ap)

        return ProfitAndLoss(
            tenant_id=str(self._tenant_id),
            period=period,
            generated_at=datetime.now(timezone.utc).isoformat(),
            revenue_lines=revenue_lines,
            total_revenue=total_revenue,
            expense_lines=expense_lines,
            total_expenses=total_expenses,
            gst_collected=gst_collected,
            qst_collected=qst_collected,
            hst_collected=hst_collected,
            gst_paid=gst_paid,
            qst_paid=qst_paid,
            hst_paid=hst_paid,
        )

    def _build_revenue_lines(self, invoices: list[Invoice]) -> list[LineItem]:
        """Aggregate AR invoices into labelled revenue line items."""
        if not invoices:
            return []
        total = sum((inv.subtotal for inv in invoices), Decimal("0"))
        return [
            LineItem(label="Chiffre d'affaires brut", amount=total, indent=1),
        ]

    def _build_expense_lines(self, invoices: list[Invoice]) -> list[LineItem]:
        """Aggregate AP invoices into labelled expense line items."""
        if not invoices:
            return []
        total = sum((inv.subtotal for inv in invoices), Decimal("0"))
        return [
            LineItem(label="Charges d'exploitation", amount=total, indent=1),
        ]

    # ── Balance sheet ─────────────────────────────────────────────────────────

    async def get_balance_sheet(self, as_of_date: date) -> BalanceSheet:
        """Build a simplified balance sheet snapshot as of a given date.

        Args:
            as_of_date: Snapshot date (invoices created on or before this date
                        with outstanding status are counted).

        Returns:
            Populated BalanceSheet schema.
        """
        # Cash: sum of active CAD bank accounts
        stmt_cash = select(func.coalesce(func.sum(BankAccount.current_balance), 0)).where(
            and_(
                BankAccount.tenant_id == self._tenant_id,
                BankAccount.is_active.is_(True),
                BankAccount.currency == "CAD",
            )
        )
        cash_result = await self._db.execute(stmt_cash)
        cash = Decimal(str(cash_result.scalar() or 0))

        # Accounts Receivable: outstanding AR
        stmt_ar = select(
            func.coalesce(
                func.sum(Invoice.total_amount - Invoice.amount_paid), 0
            )
        ).where(
            and_(
                Invoice.tenant_id == self._tenant_id,
                Invoice.invoice_type == InvoiceType.RECEIVABLE,
                Invoice.issue_date <= as_of_date,
                Invoice.status.in_([s.value for s in _OUTSTANDING_STATUSES]),
            )
        )
        ar_result = await self._db.execute(stmt_ar)
        accounts_receivable = Decimal(str(ar_result.scalar() or 0))

        # Accounts Payable: outstanding AP
        stmt_ap = select(
            func.coalesce(
                func.sum(Invoice.total_amount - Invoice.amount_paid), 0
            )
        ).where(
            and_(
                Invoice.tenant_id == self._tenant_id,
                Invoice.invoice_type == InvoiceType.PAYABLE,
                Invoice.issue_date <= as_of_date,
                Invoice.status.in_([s.value for s in _OUTSTANDING_STATUSES]),
            )
        )
        ap_result = await self._db.execute(stmt_ap)
        accounts_payable = Decimal(str(ap_result.scalar() or 0))

        # Tax remittance as liability (approximate — use full period to date)
        tax_stmt = await self.get_tax_remittance(date(as_of_date.year, 1, 1), as_of_date)
        taxes_payable = max(Decimal("0"), tax_stmt.total_owing)

        total_assets = cash + accounts_receivable
        total_liabilities = accounts_payable + taxes_payable

        return BalanceSheet(
            tenant_id=str(self._tenant_id),
            as_of_date=as_of_date,
            generated_at=datetime.now(timezone.utc).isoformat(),
            cash_and_equivalents=cash,
            accounts_receivable=accounts_receivable,
            total_assets=total_assets,
            accounts_payable=accounts_payable,
            taxes_payable=taxes_payable,
            total_liabilities=total_liabilities,
        )

    # ── Tax remittance ────────────────────────────────────────────────────────

    async def get_tax_remittance(
        self, start_date: date, end_date: date
    ) -> TaxRemittanceSummary:
        """Compute taxes collected (AR) vs. input tax credits (AP) for a period.

        Used to populate GST/HST (RC151) and QST (VDZ-471) returns.

        Args:
            start_date: First day of the remittance period.
            end_date:   Last day of the remittance period.

        Returns:
            TaxRemittanceSummary with gross taxes and net owing.
        """
        stmt = select(Invoice).where(
            and_(
                Invoice.tenant_id == self._tenant_id,
                Invoice.issue_date >= start_date,
                Invoice.issue_date <= end_date,
                Invoice.status.in_([s.value for s in _REALISED_STATUSES]),
            )
        )
        result = await self._db.execute(stmt)
        invoices = list(result.scalars().all())

        ar = [inv for inv in invoices if inv.invoice_type == InvoiceType.RECEIVABLE]
        ap = [inv for inv in invoices if inv.invoice_type == InvoiceType.PAYABLE]

        return TaxRemittanceSummary(
            tenant_id=str(self._tenant_id),
            period=ReportPeriod(start_date=start_date, end_date=end_date),
            generated_at=datetime.now(timezone.utc).isoformat(),
            gst_on_sales=sum((inv.gst_amount for inv in ar), Decimal("0")),
            qst_on_sales=sum((inv.qst_amount for inv in ar), Decimal("0")),
            hst_on_sales=sum((inv.hst_amount for inv in ar), Decimal("0")),
            gst_itc=sum((inv.gst_amount for inv in ap), Decimal("0")),
            qst_itc=sum((inv.qst_amount for inv in ap), Decimal("0")),
            hst_itc=sum((inv.hst_amount for inv in ap), Decimal("0")),
        )
