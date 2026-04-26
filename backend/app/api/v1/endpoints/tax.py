"""Tax calculation endpoints — QC/ON multi-province."""
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator

from app.core.auth.rbac import Role, get_current_user, require_role
from app.modules.tax.engine import Province, TaxBreakdown, calculate_tax, extract_tax_from_total

router = APIRouter()


class TaxCalculateRequest(BaseModel):
    """Request schema for tax calculation.

    Attributes:
        subtotal: Pre-tax amount in CAD (max 2 decimal places).
        province: Canadian province code (QC or ON).
    """
    subtotal: Decimal = Field(..., gt=0, decimal_places=2, description="Pre-tax amount in CAD")
    province: Province

    @field_validator("subtotal", mode="before")
    @classmethod
    def parse_subtotal(cls, v: object) -> Decimal:
        """Ensure subtotal is parsed as Decimal, not float.

        Args:
            v: Raw input value.

        Returns:
            Decimal representation.
        """
        return Decimal(str(v))


class TaxCalculateResponse(BaseModel):
    """Tax calculation result.

    Attributes:
        subtotal: Pre-tax amount.
        gst_amount: GST component (QC only).
        qst_amount: QST component (QC only).
        hst_amount: HST amount (ON only).
        total_tax: Total tax amount.
        total: Final amount including taxes.
        province: Province applied.
    """
    subtotal: Decimal
    gst_amount: Decimal | None
    qst_amount: Decimal | None
    hst_amount: Decimal | None
    total_tax: Decimal
    total: Decimal
    province: Province

    model_config = {"from_attributes": True}


def _breakdown_to_response(b: TaxBreakdown) -> TaxCalculateResponse:
    """Convert TaxBreakdown NamedTuple to response schema.

    Args:
        b: Tax breakdown result from engine.

    Returns:
        API response schema.
    """
    return TaxCalculateResponse(
        subtotal=b.subtotal,
        gst_amount=b.gst_amount,
        qst_amount=b.qst_amount,
        hst_amount=b.hst_amount,
        total_tax=b.total_tax,
        total=b.total,
        province=b.province,
    )


@router.post(
    "/calculate",
    response_model=TaxCalculateResponse,
    summary="Calculate taxes for a given subtotal and province",
)
async def calculate(
    body: TaxCalculateRequest,
    _user: object = Depends(require_role(Role.VIEWER)),
) -> TaxCalculateResponse:
    """Calculate GST/QST (QC) or HST (ON) for a subtotal.

    Args:
        body: Tax calculation request with subtotal and province.
        _user: Authenticated user (minimum role: viewer).

    Returns:
        Full tax breakdown with all components.

    Example:
        POST /api/v1/tax/calculate
        {"subtotal": "1000.00", "province": "QC"}
        → {"gst_amount": "50.00", "qst_amount": "99.75", "total_tax": "149.75", "total": "1149.75"}
    """
    breakdown = calculate_tax(body.subtotal, body.province)
    return _breakdown_to_response(breakdown)


@router.post(
    "/reverse",
    response_model=TaxCalculateResponse,
    summary="Extract taxes from a tax-inclusive total (reverse calculation)",
)
async def reverse_calculate(
    body: TaxCalculateRequest,
    _user: object = Depends(require_role(Role.VIEWER)),
) -> TaxCalculateResponse:
    """Back-calculate tax components from a total-inclusive amount.

    Useful when reconciling bank imports where only the total is known.

    Args:
        body: Request — field 'subtotal' represents the tax-inclusive total here.
        _user: Authenticated user (minimum role: viewer).

    Returns:
        Tax breakdown with extracted pre-tax subtotal and tax components.
    """
    breakdown = extract_tax_from_total(body.subtotal, body.province)
    return _breakdown_to_response(breakdown)
