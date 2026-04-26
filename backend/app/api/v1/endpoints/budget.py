"""Budget API endpoints — CRUD, approval, variance report."""
import math
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.rbac import Role, TokenPayload, get_current_user, require_role
from app.core.db.session import get_db
from app.core.events.bus import event_bus
from app.modules.budget.models import BudgetStatus
from app.modules.budget.schemas import (
    BudgetCreate,
    BudgetListResponse,
    BudgetListItem,
    BudgetResponse,
    BudgetUpdate,
    VarianceReport,
)
from app.modules.budget.service import (
    BudgetNotFoundError,
    BudgetService,
    BudgetStateError,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_service(
    db: AsyncSession = Depends(get_db),
    user: TokenPayload = Depends(get_current_user),
) -> BudgetService:
    """FastAPI dependency — create BudgetService scoped to current tenant.

    Args:
        db: Injected async DB session.
        user: Authenticated token payload.

    Returns:
        BudgetService for the current tenant.
    """
    return BudgetService(db=db, event_bus=event_bus, tenant_id=user.tenant_id)


@router.post(
    "",
    response_model=BudgetResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new budget",
)
async def create_budget(
    body: BudgetCreate,
    user: TokenPayload = Depends(require_role(Role.DAF)),
    svc: BudgetService = Depends(_get_service),
) -> BudgetResponse:
    """Create a budget plan with optional initial lines.

    Args:
        body: Budget creation payload.
        user: Authenticated user (minimum role: daf).
        svc: Budget service.

    Returns:
        Created budget with lines.
    """
    try:
        budget = await svc.create_budget(body, user_id=user.sub)
        return BudgetResponse.model_validate(budget)
    except Exception as exc:
        if "uq_budget_name_year_per_tenant" in str(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Budget '{body.name}' already exists for fiscal year {body.fiscal_year}",
            )
        raise


@router.get(
    "",
    response_model=BudgetListResponse,
    summary="List budgets",
)
async def list_budgets(
    fiscal_year: int | None = Query(default=None),
    budget_status: BudgetStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    _user: TokenPayload = Depends(require_role(Role.VIEWER)),
    svc: BudgetService = Depends(_get_service),
) -> BudgetListResponse:
    """List budgets with optional fiscal year and status filter.

    Args:
        fiscal_year: Filter by fiscal year.
        budget_status: Filter by status.
        page: Page number.
        page_size: Items per page.
        _user: Authenticated user.
        svc: Budget service.

    Returns:
        Paginated budget list.
    """
    budgets, total = await svc.list_budgets(
        fiscal_year=fiscal_year, status=budget_status, page=page, page_size=page_size
    )
    return BudgetListResponse(
        items=[BudgetListItem.model_validate(b) for b in budgets],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get(
    "/{budget_id}",
    response_model=BudgetResponse,
    summary="Get a budget with all lines",
)
async def get_budget(
    budget_id: UUID,
    _user: TokenPayload = Depends(require_role(Role.VIEWER)),
    svc: BudgetService = Depends(_get_service),
) -> BudgetResponse:
    """Fetch a budget with all lines and variance.

    Args:
        budget_id: Budget UUID.
        _user: Authenticated user.
        svc: Budget service.

    Returns:
        Full budget response.
    """
    try:
        budget = await svc.get_budget(budget_id)
        return BudgetResponse.model_validate(budget)
    except BudgetNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")


@router.patch(
    "/{budget_id}",
    response_model=BudgetResponse,
    summary="Update a DRAFT budget",
)
async def update_budget(
    budget_id: UUID,
    body: BudgetUpdate,
    user: TokenPayload = Depends(require_role(Role.DAF)),
    svc: BudgetService = Depends(_get_service),
) -> BudgetResponse:
    """Update a DRAFT budget's name or notes.

    Args:
        budget_id: Budget UUID.
        body: Update payload.
        user: Authenticated user (minimum role: daf).
        svc: Budget service.

    Returns:
        Updated budget.
    """
    try:
        budget = await svc.update_budget(budget_id, body)
        return BudgetResponse.model_validate(budget)
    except BudgetNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")
    except BudgetStateError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.post(
    "/{budget_id}/approve",
    response_model=BudgetResponse,
    summary="Approve a budget (DRAFT → APPROVED)",
)
async def approve_budget(
    budget_id: UUID,
    user: TokenPayload = Depends(require_role(Role.DAF)),
    svc: BudgetService = Depends(_get_service),
) -> BudgetResponse:
    """Approve a budget plan. Requires DAF role.

    Args:
        budget_id: Budget UUID.
        user: Authenticated user (minimum role: daf).
        svc: Budget service.

    Returns:
        Approved budget.
    """
    try:
        budget = await svc.approve_budget(budget_id, user_id=user.sub)
        return BudgetResponse.model_validate(budget)
    except BudgetNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")
    except BudgetStateError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.get(
    "/{budget_id}/variance",
    response_model=VarianceReport,
    summary="Budget vs. actuals variance report",
)
async def variance_report(
    budget_id: UUID,
    _user: TokenPayload = Depends(require_role(Role.VIEWER)),
    svc: BudgetService = Depends(_get_service),
) -> VarianceReport:
    """Generate a budget vs. actuals variance report by category.

    Args:
        budget_id: Budget UUID.
        _user: Authenticated user.
        svc: Budget service.

    Returns:
        VarianceReport with per-category variance and grand totals.
    """
    try:
        return await svc.get_variance_report(budget_id)
    except BudgetNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")
