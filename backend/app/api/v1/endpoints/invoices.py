"""Invoicing API endpoints — full CRUD + payment + aging report."""
import math
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.rbac import Role, TokenPayload, get_current_user, require_role
from app.core.db.session import get_db
from app.core.events.bus import event_bus
from app.modules.invoicing.models import InvoiceStatus, InvoiceType
from app.modules.invoicing.schemas import (
    AgingReport,
    InvoiceCreate,
    InvoiceListResponse,
    InvoiceResponse,
    InvoiceUpdate,
    PaymentCreate,
    PaymentResponse,
)
from app.modules.invoicing.service import (
    InvoiceNotFoundError,
    InvoiceService,
    InvoiceStateError,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_service(
    db: AsyncSession = Depends(get_db),
    user: TokenPayload = Depends(get_current_user),
) -> InvoiceService:
    """FastAPI dependency — create an InvoiceService scoped to the current tenant.

    Args:
        db: Injected async DB session.
        user: Authenticated token payload.

    Returns:
        InvoiceService for the current tenant.
    """
    return InvoiceService(db=db, event_bus=event_bus, tenant_id=user.tenant_id)


@router.post(
    "",
    response_model=InvoiceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new invoice (AR or AP)",
)
async def create_invoice(
    body: InvoiceCreate,
    user: TokenPayload = Depends(require_role(Role.ACCOUNTANT)),
    svc: InvoiceService = Depends(_get_service),
) -> InvoiceResponse:
    """Create a new AR or AP invoice with auto-calculated taxes.

    Args:
        body: Invoice creation payload.
        user: Authenticated user (minimum role: accountant).
        svc: Injected invoice service.

    Returns:
        Created invoice with full tax breakdown.

    Raises:
        HTTPException 409: If invoice number already exists for this tenant.
    """
    try:
        invoice = await svc.create_invoice(body, user_id=user.sub)
        return InvoiceResponse.model_validate(invoice)
    except Exception as exc:
        if "uq_invoice_number_per_tenant" in str(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invoice number '{body.invoice_number}' already exists",
            )
        logger.exception("Unexpected error creating invoice")
        raise


@router.get(
    "",
    response_model=InvoiceListResponse,
    summary="List invoices with filters and pagination",
)
async def list_invoices(
    invoice_type: InvoiceType | None = Query(default=None),
    inv_status: InvoiceStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    _user: TokenPayload = Depends(require_role(Role.VIEWER)),
    svc: InvoiceService = Depends(_get_service),
) -> InvoiceListResponse:
    """List invoices for the authenticated tenant.

    Args:
        invoice_type: Filter by receivable or payable.
        inv_status: Filter by invoice status.
        page: Page number (1-based).
        page_size: Items per page (max 100).
        _user: Authenticated user.
        svc: Invoice service.

    Returns:
        Paginated invoice list.
    """
    invoices, total = await svc.list_invoices(
        invoice_type=invoice_type, status=inv_status, page=page, page_size=page_size
    )
    from app.modules.invoicing.schemas import InvoiceListItem
    return InvoiceListResponse(
        items=[InvoiceListItem.model_validate(inv) for inv in invoices],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get(
    "/reports/aging",
    response_model=AgingReport,
    summary="Balance aging report (AR or AP)",
)
async def aging_report(
    invoice_type: InvoiceType = Query(...),
    _user: TokenPayload = Depends(require_role(Role.VIEWER)),
    svc: InvoiceService = Depends(_get_service),
) -> AgingReport:
    """Compute AR or AP balance aging report as of today.

    Args:
        invoice_type: receivable (AR) or payable (AP).
        _user: Authenticated user.
        svc: Invoice service.

    Returns:
        AgingReport with DSO/DPO breakdown bucketed by overdue days.
    """
    return await svc.get_aging_report(invoice_type)


@router.get(
    "/{invoice_id}",
    response_model=InvoiceResponse,
    summary="Get a single invoice by ID",
)
async def get_invoice(
    invoice_id: UUID,
    _user: TokenPayload = Depends(require_role(Role.VIEWER)),
    svc: InvoiceService = Depends(_get_service),
) -> InvoiceResponse:
    """Fetch a single invoice with all lines and payment history.

    Args:
        invoice_id: Invoice UUID.
        _user: Authenticated user.
        svc: Invoice service.

    Returns:
        Full invoice response.

    Raises:
        HTTPException 404: If invoice not found.
    """
    try:
        invoice = await svc.get_invoice(invoice_id)
        return InvoiceResponse.model_validate(invoice)
    except InvoiceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")


@router.patch(
    "/{invoice_id}",
    response_model=InvoiceResponse,
    summary="Update a DRAFT invoice",
)
async def update_invoice(
    invoice_id: UUID,
    body: InvoiceUpdate,
    user: TokenPayload = Depends(require_role(Role.ACCOUNTANT)),
    svc: InvoiceService = Depends(_get_service),
) -> InvoiceResponse:
    """Update mutable fields on a DRAFT invoice.

    Args:
        invoice_id: Invoice UUID.
        body: Fields to update.
        user: Authenticated user (minimum role: accountant).
        svc: Invoice service.

    Returns:
        Updated invoice.
    """
    try:
        invoice = await svc.update_invoice(invoice_id, body)
        return InvoiceResponse.model_validate(invoice)
    except InvoiceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    except InvoiceStateError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.post(
    "/{invoice_id}/send",
    response_model=InvoiceResponse,
    summary="Mark invoice as SENT",
)
async def send_invoice(
    invoice_id: UUID,
    user: TokenPayload = Depends(require_role(Role.ACCOUNTANT)),
    svc: InvoiceService = Depends(_get_service),
) -> InvoiceResponse:
    """Transition invoice from DRAFT to SENT.

    Args:
        invoice_id: Invoice UUID.
        user: Authenticated user.
        svc: Invoice service.

    Returns:
        Updated invoice.
    """
    try:
        invoice = await svc.send_invoice(invoice_id)
        return InvoiceResponse.model_validate(invoice)
    except InvoiceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    except InvoiceStateError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.post(
    "/{invoice_id}/cancel",
    response_model=InvoiceResponse,
    summary="Cancel an invoice",
)
async def cancel_invoice(
    invoice_id: UUID,
    user: TokenPayload = Depends(require_role(Role.DAF)),
    svc: InvoiceService = Depends(_get_service),
) -> InvoiceResponse:
    """Cancel an invoice — requires DAF role minimum.

    Args:
        invoice_id: Invoice UUID.
        user: Authenticated user (minimum role: daf).
        svc: Invoice service.

    Returns:
        Cancelled invoice.
    """
    try:
        invoice = await svc.cancel_invoice(invoice_id)
        return InvoiceResponse.model_validate(invoice)
    except InvoiceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    except InvoiceStateError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.post(
    "/{invoice_id}/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a payment against an invoice",
)
async def record_payment(
    invoice_id: UUID,
    body: PaymentCreate,
    user: TokenPayload = Depends(require_role(Role.ACCOUNTANT)),
    svc: InvoiceService = Depends(_get_service),
) -> PaymentResponse:
    """Record a partial or full payment.

    Automatically transitions invoice to PARTIALLY_PAID or PAID.

    Args:
        invoice_id: Invoice UUID.
        body: Payment details.
        user: Authenticated user (minimum role: accountant).
        svc: Invoice service.

    Returns:
        Created payment record.
    """
    try:
        payment = await svc.record_payment(invoice_id, body, user_id=user.sub)
        return PaymentResponse.model_validate(payment)
    except InvoiceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    except InvoiceStateError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
