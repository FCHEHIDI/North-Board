"""Treasury API endpoints — bank accounts, import OFX/CSV, reconciliation."""
import math
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.rbac import Role, TokenPayload, get_current_user, require_role
from app.core.db.session import get_db
from app.core.events.bus import event_bus
from app.modules.treasury.models import ReconciliationStatus
from app.modules.treasury.schemas import (
    BankAccountCreate,
    BankAccountResponse,
    BankAccountUpdate,
    ImportResult,
    ReconcileRequest,
    TransactionListResponse,
    TransactionResponse,
    TreasurySummary,
)
from app.modules.treasury.service import (
    AccountNotFoundError,
    TransactionNotFoundError,
    TreasuryService,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_service(
    db: AsyncSession = Depends(get_db),
    user: TokenPayload = Depends(get_current_user),
) -> TreasuryService:
    """FastAPI dependency — create TreasuryService scoped to current tenant.

    Args:
        db: Injected async DB session.
        user: Authenticated token payload.

    Returns:
        TreasuryService for the current tenant.
    """
    return TreasuryService(db=db, event_bus=event_bus, tenant_id=user.tenant_id)


# ── Summary ───────────────────────────────────────────────────────────────────

@router.get(
    "/summary",
    response_model=TreasurySummary,
    summary="Treasury dashboard summary (balances + unreconciled count)",
)
async def get_summary(
    _user: TokenPayload = Depends(require_role(Role.VIEWER)),
    svc: TreasuryService = Depends(_get_service),
) -> TreasurySummary:
    """Get treasury dashboard summary for DAF Cockpit.

    Returns:
        Total CAD/USD balances, unreconciled count, and account list.
    """
    return await svc.get_summary()


# ── Bank Accounts ─────────────────────────────────────────────────────────────

@router.post(
    "/accounts",
    response_model=BankAccountResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a bank account",
)
async def create_account(
    body: BankAccountCreate,
    user: TokenPayload = Depends(require_role(Role.DAF)),
    svc: TreasuryService = Depends(_get_service),
) -> BankAccountResponse:
    """Create a new bank account (requires DAF role).

    Args:
        body: Account creation payload.
        user: Authenticated user.
        svc: Treasury service.

    Returns:
        Created bank account.
    """
    try:
        account = await svc.create_account(body)
        return BankAccountResponse.model_validate(account)
    except Exception as exc:
        if "uq_account_name_per_tenant" in str(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Account name '{body.name}' already exists",
            )
        raise


@router.get(
    "/accounts",
    response_model=list[BankAccountResponse],
    summary="List bank accounts",
)
async def list_accounts(
    active_only: bool = Query(default=True),
    _user: TokenPayload = Depends(require_role(Role.VIEWER)),
    svc: TreasuryService = Depends(_get_service),
) -> list[BankAccountResponse]:
    """List bank accounts for the tenant.

    Args:
        active_only: Return only active accounts.
        _user: Authenticated user.
        svc: Treasury service.

    Returns:
        List of bank accounts.
    """
    accounts = await svc.list_accounts(active_only=active_only)
    return [BankAccountResponse.model_validate(a) for a in accounts]


@router.get(
    "/accounts/{account_id}",
    response_model=BankAccountResponse,
    summary="Get a bank account by ID",
)
async def get_account(
    account_id: UUID,
    _user: TokenPayload = Depends(require_role(Role.VIEWER)),
    svc: TreasuryService = Depends(_get_service),
) -> BankAccountResponse:
    """Fetch a single bank account.

    Args:
        account_id: Account UUID.
        _user: Authenticated user.
        svc: Treasury service.

    Returns:
        Bank account details.
    """
    try:
        account = await svc.get_account(account_id)
        return BankAccountResponse.model_validate(account)
    except AccountNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")


@router.patch(
    "/accounts/{account_id}",
    response_model=BankAccountResponse,
    summary="Update a bank account",
)
async def update_account(
    account_id: UUID,
    body: BankAccountUpdate,
    user: TokenPayload = Depends(require_role(Role.DAF)),
    svc: TreasuryService = Depends(_get_service),
) -> BankAccountResponse:
    """Update bank account name or active status.

    Args:
        account_id: Account UUID.
        body: Update payload.
        user: Authenticated user (minimum role: daf).
        svc: Treasury service.

    Returns:
        Updated account.
    """
    try:
        account = await svc.update_account(account_id, body)
        return BankAccountResponse.model_validate(account)
    except AccountNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")


# ── Import ────────────────────────────────────────────────────────────────────

@router.post(
    "/accounts/{account_id}/import",
    response_model=ImportResult,
    status_code=status.HTTP_201_CREATED,
    summary="Import transactions from OFX or CSV file",
)
async def import_transactions(
    account_id: UUID,
    file: UploadFile = File(..., description="OFX or CSV bank statement"),
    user: TokenPayload = Depends(require_role(Role.ACCOUNTANT)),
    svc: TreasuryService = Depends(_get_service),
) -> ImportResult:
    """Import bank transactions from an OFX or CSV file.

    Automatically detects file format. Duplicate transactions (matched by
    import_hash) are skipped — safe to re-upload the same file.

    Args:
        account_id: Target bank account UUID.
        file: Uploaded OFX or CSV file (max 10 MB).
        user: Authenticated user (minimum role: accountant).
        svc: Treasury service.

    Returns:
        Import result with counts and new balance.
    """
    # Enforce 10 MB limit
    MAX_SIZE = 10 * 1024 * 1024
    content_bytes = await file.read(MAX_SIZE + 1)
    if len(content_bytes) > MAX_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds 10 MB limit",
        )

    try:
        content = content_bytes.decode("utf-8", errors="replace")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot decode file: {exc}",
        )

    try:
        return await svc.import_transactions(account_id, content)
    except AccountNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


# ── Transactions ──────────────────────────────────────────────────────────────

@router.get(
    "/transactions",
    response_model=TransactionListResponse,
    summary="List transactions with filters",
)
async def list_transactions(
    account_id: UUID | None = Query(default=None),
    reconciliation_status: ReconciliationStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    _user: TokenPayload = Depends(require_role(Role.VIEWER)),
    svc: TreasuryService = Depends(_get_service),
) -> TransactionListResponse:
    """List bank transactions for the tenant with pagination.

    Args:
        account_id: Filter to a specific account.
        reconciliation_status: Filter by reconciliation state.
        page: Page number (1-based).
        page_size: Items per page.
        _user: Authenticated user.
        svc: Treasury service.

    Returns:
        Paginated transaction list.
    """
    txns, total = await svc.list_transactions(
        account_id=account_id,
        reconciliation_status=reconciliation_status,
        page=page,
        page_size=page_size,
    )
    return TransactionListResponse(
        items=[TransactionResponse.model_validate(t) for t in txns],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.patch(
    "/transactions/{transaction_id}/reconcile",
    response_model=TransactionResponse,
    summary="Reconcile a bank transaction",
)
async def reconcile_transaction(
    transaction_id: UUID,
    body: ReconcileRequest,
    user: TokenPayload = Depends(require_role(Role.ACCOUNTANT)),
    svc: TreasuryService = Depends(_get_service),
) -> TransactionResponse:
    """Manually reconcile a bank transaction.

    Args:
        transaction_id: Transaction UUID.
        body: Reconciliation details.
        user: Authenticated user (minimum role: accountant).
        svc: Treasury service.

    Returns:
        Updated transaction.
    """
    try:
        txn = await svc.reconcile_transaction(transaction_id, body, user_id=user.sub)
        return TransactionResponse.model_validate(txn)
    except TransactionNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found"
        )
