"""Reporting schemas — P&L, bilan simplifié, flux de trésorerie."""
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, computed_field


# ── Common ─────────────────────────────────────────────────────────────────────

class ReportPeriod(BaseModel):
    """Date range for a report."""
    start_date: date
    end_date: date


class LineItem(BaseModel):
    """Single labelled amount line in a financial statement."""
    label: str
    amount: Decimal = Field(decimal_places=2)
    is_subtotal: bool = False
    is_total: bool = False
    indent: int = 0  # 0 = section header, 1 = normal line, 2 = sub-line


# ── Profit & Loss ──────────────────────────────────────────────────────────────

class PLSection(BaseModel):
    """One section of the P&L (e.g. Revenue, Operating Expenses)."""
    title: str
    lines: list[LineItem]
    section_total: Decimal


class ProfitAndLoss(BaseModel):
    """Income statement for a fiscal period.

    Revenue categories come from BudgetCategory.REVENUE_*.
    Expense categories come from BudgetCategory.EXPENSE_*.
    Actuals are sourced from:
      - Revenue: paid/partially-paid receivable invoices (excl. taxes)
      - Expenses: paid/partially-paid payable invoices (excl. taxes)
    """
    tenant_id: str
    period: ReportPeriod
    currency: str = "CAD"
    generated_at: str  # ISO datetime

    # Revenue
    revenue_lines: list[LineItem]
    total_revenue: Decimal

    # Expenses
    expense_lines: list[LineItem]
    total_expenses: Decimal

    # Tax collected / paid
    gst_collected: Decimal   # GST on AR invoices
    qst_collected: Decimal   # QST on AR invoices
    hst_collected: Decimal   # HST on AR invoices
    gst_paid: Decimal        # GST on AP invoices
    qst_paid: Decimal        # QST on AP invoices
    hst_paid: Decimal        # HST on AP invoices

    @computed_field  # type: ignore[misc]
    @property
    def net_gst(self) -> Decimal:
        """GST à remettre (collecté - payé en intrants)."""
        return self.gst_collected - self.gst_paid

    @computed_field  # type: ignore[misc]
    @property
    def net_qst(self) -> Decimal:
        """QST à remettre."""
        return self.qst_collected - self.qst_paid

    @computed_field  # type: ignore[misc]
    @property
    def net_hst(self) -> Decimal:
        """HST à remettre."""
        return self.hst_collected - self.hst_paid

    @computed_field  # type: ignore[misc]
    @property
    def ebitda(self) -> Decimal:
        """EBITDA = Revenue − Operating Expenses (before D&A and interest)."""
        da = sum(
            line.amount for line in self.expense_lines
            if "depreciation" in line.label.lower() or "amortissement" in line.label.lower()
        )
        interest = sum(
            line.amount for line in self.expense_lines
            if "interest" in line.label.lower() or "intérêt" in line.label.lower()
        )
        return self.total_revenue - self.total_expenses + Decimal(str(da)) + Decimal(str(interest))

    @computed_field  # type: ignore[misc]
    @property
    def net_income(self) -> Decimal:
        """Net income = Total Revenue − Total Expenses."""
        return self.total_revenue - self.total_expenses

    @computed_field  # type: ignore[misc]
    @property
    def net_margin_pct(self) -> Decimal | None:
        """Net margin percentage (None if revenue = 0)."""
        if self.total_revenue == Decimal("0"):
            return None
        return (self.net_income / self.total_revenue * 100).quantize(Decimal("0.01"))


# ── Bilan simplifié ────────────────────────────────────────────────────────────

class BalanceSheet(BaseModel):
    """Simplified balance sheet derived from invoices + treasury data.

    Assets:
      - Cash: sum of bank account balances (CAD)
      - Accounts Receivable: total outstanding AR invoices
    Liabilities:
      - Accounts Payable: total outstanding AP invoices
      - Taxes Payable: net GST/QST/HST owed
    Equity:
      - Retained Earnings: cumulative net income (approximated)
    """
    tenant_id: str
    as_of_date: date
    currency: str = "CAD"
    generated_at: str

    # Assets
    cash_and_equivalents: Decimal
    accounts_receivable: Decimal
    total_assets: Decimal

    # Liabilities
    accounts_payable: Decimal
    taxes_payable: Decimal   # net GST + QST + HST owed
    total_liabilities: Decimal

    @computed_field  # type: ignore[misc]
    @property
    def net_equity(self) -> Decimal:
        """Equity = Assets − Liabilities (simplified)."""
        return self.total_assets - self.total_liabilities


# ── Tax remittance summary ─────────────────────────────────────────────────────

class TaxRemittanceSummary(BaseModel):
    """Summary of taxes collected vs. input tax credits for a period.

    Used to fill out GST/HST return (RC151) and QST return (VDZ-471).
    """
    tenant_id: str
    period: ReportPeriod
    generated_at: str

    # Collected on AR
    gst_on_sales: Decimal
    qst_on_sales: Decimal
    hst_on_sales: Decimal

    # Paid on AP (input tax credits)
    gst_itc: Decimal   # Input Tax Credits — GST
    qst_itc: Decimal   # Input Tax Refunds — QST
    hst_itc: Decimal   # Input Tax Credits — HST

    @computed_field  # type: ignore[misc]
    @property
    def gst_net_owing(self) -> Decimal:
        return self.gst_on_sales - self.gst_itc

    @computed_field  # type: ignore[misc]
    @property
    def qst_net_owing(self) -> Decimal:
        return self.qst_on_sales - self.qst_itc

    @computed_field  # type: ignore[misc]
    @property
    def hst_net_owing(self) -> Decimal:
        return self.hst_on_sales - self.hst_itc

    @computed_field  # type: ignore[misc]
    @property
    def total_owing(self) -> Decimal:
        return self.gst_net_owing + self.qst_net_owing + self.hst_net_owing


# ── Export ─────────────────────────────────────────────────────────────────────

class ExportFormat(str):
    CSV = "csv"
    XLSX = "xlsx"


ReportType = Literal["pl", "balance_sheet", "tax_remittance"]
