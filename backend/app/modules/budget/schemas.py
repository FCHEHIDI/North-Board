"""Budget Pydantic v2 schemas — request/response models."""
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.budget.models import (
    BudgetCategory,
    BudgetPeriodType,
    BudgetStatus,
)


# ── Budget Line ───────────────────────────────────────────────────────────────

class BudgetLineCreate(BaseModel):
    """Single budget line in creation payload.

    Attributes:
        category: Budget category (maps to chart of accounts).
        period_number: Period number (1-12 monthly, 1-4 quarterly, 1 annual).
        planned_amount: Planned spend/revenue for this period.
        description: Optional description.
    """
    category: BudgetCategory
    period_number: int = Field(..., ge=1, le=12)
    planned_amount: Decimal = Field(..., ge=0, decimal_places=2)
    description: str | None = Field(default=None, max_length=500)


class BudgetLineUpdate(BaseModel):
    """Update a budget line's planned amount.

    Attributes:
        planned_amount: New planned amount.
        actual_amount: Override actual (normally updated via actuals sync).
    """
    planned_amount: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    actual_amount: Decimal | None = Field(default=None, ge=0, decimal_places=2)


class BudgetLineResponse(BaseModel):
    """Budget line with variance analysis.

    Attributes:
        id: Line UUID.
        category: Budget category.
        period_number: Period index.
        planned_amount: Planned amount.
        actual_amount: Actual recorded amount.
        variance: actual - planned (positive = over budget).
        variance_pct: Variance as percentage of planned.
    """
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category: BudgetCategory
    description: str | None
    period_number: int
    planned_amount: Decimal
    actual_amount: Decimal
    variance: Decimal
    variance_pct: Decimal | None


# ── Budget ────────────────────────────────────────────────────────────────────

class BudgetCreate(BaseModel):
    """Request schema for creating a budget.

    Attributes:
        name: Budget display name.
        fiscal_year: 4-digit fiscal year (e.g. 2026).
        period_type: Granularity (monthly/quarterly/annual).
        currency: ISO 4217 code.
        notes: Optional notes.
        lines: Budget lines to create in one shot.
    """
    name: str = Field(..., min_length=1, max_length=255)
    fiscal_year: int = Field(..., ge=2020, le=2099)
    period_type: BudgetPeriodType
    currency: str = Field(default="CAD", pattern=r"^[A-Z]{3}$")
    notes: str | None = None
    lines: list[BudgetLineCreate] = Field(default_factory=list)


class BudgetUpdate(BaseModel):
    """Partial update for a DRAFT budget.

    Attributes:
        name: New display name.
        notes: Updated notes.
    """
    name: str | None = Field(default=None, min_length=1, max_length=255)
    notes: str | None = None


class BudgetResponse(BaseModel):
    """Full budget response with lines.

    Attributes:
        id: Budget UUID.
        name: Display name.
        fiscal_year: Fiscal year.
        period_type: Granularity.
        status: Current status.
        currency: Currency code.
        total_planned: Sum of all planned amounts.
        total_actual: Sum of all actual amounts.
        lines: Budget lines with variance.
    """
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    name: str
    fiscal_year: int
    period_type: BudgetPeriodType
    status: BudgetStatus
    currency: str
    notes: str | None
    approved_at: datetime | None
    created_at: datetime
    lines: list[BudgetLineResponse]

    @property
    def total_planned(self) -> Decimal:
        """Sum of all planned amounts.

        Returns:
            Total planned as Decimal.
        """
        return sum((line.planned_amount for line in self.lines), Decimal("0"))

    @property
    def total_actual(self) -> Decimal:
        """Sum of all actual amounts.

        Returns:
            Total actual as Decimal.
        """
        return sum((line.actual_amount for line in self.lines), Decimal("0"))


class BudgetListItem(BaseModel):
    """Compact budget row for list views.

    Attributes:
        id: Budget UUID.
        name: Display name.
        fiscal_year: Year.
        period_type: Granularity.
        status: Current status.
        currency: Currency code.
    """
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    fiscal_year: int
    period_type: BudgetPeriodType
    status: BudgetStatus
    currency: str
    created_at: datetime


class BudgetListResponse(BaseModel):
    """Paginated budget list.

    Attributes:
        items: Page of budgets.
        total: Total count.
        page: Current page.
        page_size: Items per page.
        pages: Total pages.
    """
    items: list[BudgetListItem]
    total: int
    page: int
    page_size: int
    pages: int


# ── Variance Report ───────────────────────────────────────────────────────────

class VarianceLine(BaseModel):
    """Single category variance row.

    Attributes:
        category: Budget category.
        planned_total: Sum planned across all periods.
        actual_total: Sum actual across all periods.
        variance: actual_total - planned_total.
        variance_pct: Percentage variance.
    """
    category: BudgetCategory
    planned_total: Decimal
    actual_total: Decimal
    variance: Decimal
    variance_pct: Decimal | None


class VarianceReport(BaseModel):
    """Budget vs. actuals variance report.

    Attributes:
        budget_id: Budget UUID.
        budget_name: Budget display name.
        fiscal_year: Fiscal year.
        lines: Per-category variance rows.
        total_planned: Grand total planned.
        total_actual: Grand total actual.
        total_variance: Grand total variance.
    """
    budget_id: UUID
    budget_name: str
    fiscal_year: int
    lines: list[VarianceLine]
    total_planned: Decimal
    total_actual: Decimal
    total_variance: Decimal
