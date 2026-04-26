"""Budget service — CRUD, approval workflow, variance analysis."""
import logging
from decimal import Decimal
from uuid import UUID, uuid4
from datetime import datetime, UTC

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.events.bus import DomainEvent, EventBus
from app.modules.budget.models import (
    Budget,
    BudgetCategory,
    BudgetLine,
    BudgetStatus,
)
from app.modules.budget.schemas import (
    BudgetCreate,
    BudgetListItem,
    BudgetResponse,
    BudgetUpdate,
    VarianceLine,
    VarianceReport,
)

logger = logging.getLogger(__name__)


class BudgetNotFoundError(Exception):
    """Raised when a budget cannot be found for the given tenant."""
    pass


class BudgetStateError(Exception):
    """Raised when an operation is invalid for the current budget status."""
    pass


class BudgetService:
    """Business logic for budget management.

    All operations are scoped to a tenant_id.
    """

    def __init__(self, db: AsyncSession, event_bus: EventBus, tenant_id: str) -> None:
        """Initialize the service.

        Args:
            db: Async SQLAlchemy session.
            event_bus: Application event bus.
            tenant_id: Current tenant UUID string.
        """
        self._db = db
        self._bus = event_bus
        self._tenant_id = UUID(tenant_id)

    # ── CRUD ──────────────────────────────────────────────────────────────────

    async def create_budget(
        self, data: BudgetCreate, user_id: str | None = None
    ) -> Budget:
        """Create a new budget with optional initial lines.

        Args:
            data: Budget creation payload.
            user_id: UUID of the user creating the budget.

        Returns:
            Persisted Budget ORM instance with lines loaded.
        """
        budget = Budget(
            id=uuid4(),
            tenant_id=self._tenant_id,
            name=data.name,
            fiscal_year=data.fiscal_year,
            period_type=data.period_type,
            status=BudgetStatus.DRAFT,
            currency=data.currency,
            notes=data.notes,
            created_by=UUID(user_id) if user_id else None,
        )

        for line_data in data.lines:
            budget.lines.append(BudgetLine(
                id=uuid4(),
                tenant_id=self._tenant_id,
                category=line_data.category,
                period_number=line_data.period_number,
                planned_amount=line_data.planned_amount,
                actual_amount=Decimal("0"),
                description=line_data.description,
            ))

        self._db.add(budget)
        await self._db.flush()

        await self._bus.publish(DomainEvent(
            event_type="budget.created",
            tenant_id=str(self._tenant_id),
            payload={
                "budget_id": str(budget.id),
                "name": budget.name,
                "fiscal_year": budget.fiscal_year,
            },
        ))

        logger.info("Budget created: id=%s name=%s year=%s", budget.id, budget.name, budget.fiscal_year)
        return budget

    async def get_budget(self, budget_id: UUID) -> Budget:
        """Fetch a budget with all lines.

        Args:
            budget_id: Budget UUID.

        Returns:
            Budget ORM instance with lines.

        Raises:
            BudgetNotFoundError: If not found for this tenant.
        """
        stmt = (
            select(Budget)
            .where(Budget.id == budget_id, Budget.tenant_id == self._tenant_id)
            .options(selectinload(Budget.lines))
        )
        result = await self._db.execute(stmt)
        budget = result.scalar_one_or_none()
        if budget is None:
            raise BudgetNotFoundError(f"Budget {budget_id} not found")
        return budget

    async def list_budgets(
        self,
        fiscal_year: int | None = None,
        status: BudgetStatus | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Budget], int]:
        """List budgets for the tenant with optional filters.

        Args:
            fiscal_year: Filter by fiscal year.
            status: Filter by status.
            page: 1-based page number.
            page_size: Items per page (max 100).

        Returns:
            Tuple of (budgets, total count).
        """
        page_size = min(page_size, 100)
        offset = (page - 1) * page_size

        base = select(Budget).where(Budget.tenant_id == self._tenant_id)
        count_base = select(func.count()).select_from(Budget).where(Budget.tenant_id == self._tenant_id)

        if fiscal_year:
            base = base.where(Budget.fiscal_year == fiscal_year)
            count_base = count_base.where(Budget.fiscal_year == fiscal_year)
        if status:
            base = base.where(Budget.status == status)
            count_base = count_base.where(Budget.status == status)

        base = base.order_by(Budget.fiscal_year.desc(), Budget.name).offset(offset).limit(page_size)

        total = (await self._db.execute(count_base)).scalar_one()
        budgets = list((await self._db.execute(base)).scalars().all())

        return budgets, total

    async def update_budget(self, budget_id: UUID, data: BudgetUpdate) -> Budget:
        """Update a DRAFT budget's metadata.

        Args:
            budget_id: Budget UUID.
            data: Update payload.

        Returns:
            Updated Budget.

        Raises:
            BudgetNotFoundError: If not found.
            BudgetStateError: If not in DRAFT status.
        """
        budget = await self.get_budget(budget_id)
        if budget.status != BudgetStatus.DRAFT:
            raise BudgetStateError(f"Only DRAFT budgets can be edited. Current: {budget.status.value}")
        for field, value in data.model_dump(exclude_none=True).items():
            setattr(budget, field, value)
        await self._db.flush()
        return budget

    async def approve_budget(self, budget_id: UUID, user_id: str | None = None) -> Budget:
        """Approve a budget (DRAFT → APPROVED).

        Args:
            budget_id: Budget UUID.
            user_id: UUID of the approving user.

        Returns:
            Approved Budget.

        Raises:
            BudgetStateError: If not in DRAFT status.
        """
        budget = await self.get_budget(budget_id)
        if budget.status != BudgetStatus.DRAFT:
            raise BudgetStateError(f"Cannot approve budget with status: {budget.status.value}")

        budget.status = BudgetStatus.APPROVED
        budget.approved_by = UUID(user_id) if user_id else None
        budget.approved_at = datetime.now(UTC)

        await self._db.flush()

        await self._bus.publish(DomainEvent(
            event_type="budget.approved",
            tenant_id=str(self._tenant_id),
            payload={"budget_id": str(budget_id), "approved_by": user_id},
        ))
        return budget

    # ── Lines ─────────────────────────────────────────────────────────────────

    async def add_line(
        self,
        budget_id: UUID,
        category: BudgetCategory,
        period_number: int,
        planned_amount: Decimal,
        description: str | None = None,
    ) -> BudgetLine:
        """Add a budget line to an existing DRAFT budget.

        Args:
            budget_id: Parent budget UUID.
            category: Budget category.
            period_number: Period index.
            planned_amount: Planned amount.
            description: Optional description.

        Returns:
            New BudgetLine.

        Raises:
            BudgetStateError: If budget is not DRAFT.
        """
        budget = await self.get_budget(budget_id)
        if budget.status != BudgetStatus.DRAFT:
            raise BudgetStateError("Cannot add lines to a non-DRAFT budget")

        line = BudgetLine(
            id=uuid4(),
            budget_id=budget_id,
            tenant_id=self._tenant_id,
            category=category,
            period_number=period_number,
            planned_amount=planned_amount,
            actual_amount=Decimal("0"),
            description=description,
        )
        self._db.add(line)
        await self._db.flush()
        return line

    async def update_actuals(
        self, budget_id: UUID, category: BudgetCategory, period_number: int, actual_amount: Decimal
    ) -> BudgetLine:
        """Update actual amount on a budget line.

        Called by the actuals-sync job that reads invoices/transactions.

        Args:
            budget_id: Parent budget UUID.
            category: Budget category.
            period_number: Period index.
            actual_amount: New actual amount.

        Returns:
            Updated BudgetLine.

        Raises:
            BudgetNotFoundError: If budget not found.
            ValueError: If line not found.
        """
        budget = await self.get_budget(budget_id)

        line = next(
            (l for l in budget.lines
             if l.category == category and l.period_number == period_number),
            None,
        )
        if line is None:
            raise ValueError(f"No line found for category={category.value} period={period_number}")

        line.actual_amount = actual_amount
        await self._db.flush()
        return line

    # ── Variance Report ───────────────────────────────────────────────────────

    async def get_variance_report(self, budget_id: UUID) -> VarianceReport:
        """Generate a budget vs. actuals variance report.

        Aggregates lines by category across all periods.

        Args:
            budget_id: Budget UUID.

        Returns:
            VarianceReport with per-category variance rows.
        """
        budget = await self.get_budget(budget_id)

        # Aggregate by category
        by_category: dict[BudgetCategory, dict[str, Decimal]] = {}
        for line in budget.lines:
            if line.category not in by_category:
                by_category[line.category] = {"planned": Decimal("0"), "actual": Decimal("0")}
            by_category[line.category]["planned"] += line.planned_amount
            by_category[line.category]["actual"] += line.actual_amount

        variance_lines: list[VarianceLine] = []
        total_planned = Decimal("0")
        total_actual = Decimal("0")

        for category, totals in sorted(by_category.items(), key=lambda x: x[0].value):
            planned = totals["planned"]
            actual = totals["actual"]
            variance = actual - planned
            variance_pct = (variance / planned * 100).quantize(Decimal("0.01")) if planned != 0 else None

            variance_lines.append(VarianceLine(
                category=category,
                planned_total=planned,
                actual_total=actual,
                variance=variance,
                variance_pct=variance_pct,
            ))
            total_planned += planned
            total_actual += actual

        return VarianceReport(
            budget_id=budget_id,
            budget_name=budget.name,
            fiscal_year=budget.fiscal_year,
            lines=variance_lines,
            total_planned=total_planned,
            total_actual=total_actual,
            total_variance=total_actual - total_planned,
        )
