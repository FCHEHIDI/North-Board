"""Budget ORM models — budget lines, periods, and actuals tracking."""
import enum
from decimal import Decimal
from uuid import UUID, uuid4
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.core.db.session import Base


class BudgetPeriodType(str, enum.Enum):
    """Granularity of a budget period."""
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"


class BudgetCategory(str, enum.Enum):
    """Standard DAF budget categories — values match DB budgetcategory enum."""
    # Revenue
    REVENUE_SALES = "revenue_sales"
    REVENUE_SERVICES = "revenue_services"
    # Operating Expenses
    EXPENSE_SALARIES = "expense_salaries"
    EXPENSE_RENT = "expense_rent"
    EXPENSE_MARKETING = "expense_marketing"
    EXPENSE_IT = "expense_it"
    EXPENSE_PROFESSIONAL = "expense_professional"
    EXPENSE_TRAVEL = "expense_travel"
    EXPENSE_SUPPLIES = "expense_supplies"
    EXPENSE_OTHER = "expense_other"
    # Financial
    EXPENSE_INTEREST = "expense_interest"
    EXPENSE_DEPRECIATION = "expense_depreciation"
    EXPENSE_TAXES = "expense_taxes"


class BudgetStatus(str, enum.Enum):
    """Budget lifecycle status."""
    DRAFT = "draft"
    APPROVED = "approved"
    CLOSED = "closed"


class Budget(Base):
    """A budget plan for a specific fiscal year."""
    __tablename__ = "budgets"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    period_type: Mapped[BudgetPeriodType] = mapped_column(
        Enum(BudgetPeriodType, name="budgetperiodtype", create_type=False, values_callable=lambda obj: [e.value for e in obj]), nullable=False
    )
    status: Mapped[BudgetStatus] = mapped_column(
        Enum(BudgetStatus, name="budgetstatus", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=BudgetStatus.DRAFT,
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CAD")
    notes: Mapped[str | None] = mapped_column(Text)
    approved_by: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    approved_at: Mapped[datetime | None] = mapped_column()
    created_by: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    lines: Mapped[list["BudgetLine"]] = relationship(
        "BudgetLine", back_populates="budget", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", "fiscal_year", name="uq_budget_name_year_per_tenant"),
        Index("ix_budgets_tenant", "tenant_id"),
    )


class BudgetLine(Base):
    """A single budget line — planned amount for a category in a period."""
    __tablename__ = "budget_lines"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    budget_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("budgets.id", ondelete="CASCADE"), nullable=False
    )
    tenant_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)

    category: Mapped[BudgetCategory] = mapped_column(
        Enum(BudgetCategory, name="budgetcategory", create_type=False, values_callable=lambda obj: [e.value for e in obj]), nullable=False
    )
    description: Mapped[str | None] = mapped_column(String(500))

    # Period: for MONTHLY → period_number = 1..12; QUARTERLY → 1..4; ANNUAL → 1
    period_number: Mapped[int] = mapped_column(Integer, nullable=False)

    planned_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    actual_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), nullable=False, default=Decimal("0")
    )

    budget: Mapped["Budget"] = relationship("Budget", back_populates="lines")

    __table_args__ = (
        UniqueConstraint("budget_id", "category", "period_number", name="uq_budget_line_category_period"),
        CheckConstraint("period_number >= 1 AND period_number <= 12", name="ck_period_number_range"),
        Index("ix_budget_lines_budget", "budget_id"),
        Index("ix_budget_lines_tenant_category", "tenant_id", "category"),
    )

    @property
    def variance(self) -> Decimal:
        """Variance = actual - planned (positive = over budget).

        Returns:
            Variance amount as Decimal.
        """
        return self.actual_amount - self.planned_amount

    @property
    def variance_pct(self) -> Decimal | None:
        """Variance percentage relative to planned (None if planned is zero).

        Returns:
            Percentage as Decimal, or None if planned is zero.
        """
        if self.planned_amount == 0:
            return None
        return (self.variance / self.planned_amount * 100).quantize(Decimal("0.01"))
