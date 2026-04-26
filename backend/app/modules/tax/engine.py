"""Tax Engine — Canadian multi-province tax rules (QC/ON).

Tax rates (2024/2025):
  - Quebec:  GST 5%  + QST 9.975% = 14.975%
  - Ontario: HST 13% (combined GST/PST)

All tax calculations use Decimal arithmetic to avoid floating-point errors
in financial computations — critical for CRA/RQ compliance.
"""
import logging
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import NamedTuple

logger = logging.getLogger(__name__)

# Cent precision for CAD amounts
CENT = Decimal("0.01")


class Province(StrEnum):
    """Canadian provinces supported by NorthLedger MVP."""
    QUEBEC = "QC"
    ONTARIO = "ON"


class TaxType(StrEnum):
    """Tax type identifiers."""
    GST = "GST"   # Federal Goods and Services Tax
    QST = "QST"   # Quebec Sales Tax (TVQ)
    HST = "HST"   # Harmonized Sales Tax (Ontario)


# ── Tax rates by province ────────────────────────────────────────────────────
_TAX_RATES: dict[Province, dict[TaxType, Decimal]] = {
    Province.QUEBEC: {
        TaxType.GST: Decimal("0.05"),
        TaxType.QST: Decimal("0.09975"),
    },
    Province.ONTARIO: {
        TaxType.HST: Decimal("0.13"),
    },
}


class TaxBreakdown(NamedTuple):
    """Result of a tax calculation.

    Attributes:
        subtotal: Pre-tax amount.
        gst_amount: GST component (QC) or None.
        qst_amount: QST component (QC) or None.
        hst_amount: HST (ON) or None.
        total_tax: Sum of all tax amounts.
        total: subtotal + total_tax.
        province: Province used for calculation.
    """
    subtotal: Decimal
    gst_amount: Decimal | None
    qst_amount: Decimal | None
    hst_amount: Decimal | None
    total_tax: Decimal
    total: Decimal
    province: Province


def calculate_tax(subtotal: Decimal, province: Province) -> TaxBreakdown:
    """Calculate taxes for a given subtotal and province.

    Args:
        subtotal: Pre-tax amount in CAD. Must be positive.
        province: Canadian province to apply tax rules for.

    Returns:
        TaxBreakdown with all tax components and total.

    Raises:
        ValueError: If subtotal is negative or province is unsupported.
    """
    if subtotal < Decimal("0"):
        raise ValueError(f"Subtotal cannot be negative: {subtotal}")

    rates = _TAX_RATES.get(province)
    if rates is None:
        raise ValueError(f"Unsupported province: {province}")

    gst_amount: Decimal | None = None
    qst_amount: Decimal | None = None
    hst_amount: Decimal | None = None

    if province == Province.QUEBEC:
        gst_amount = (subtotal * rates[TaxType.GST]).quantize(CENT, rounding=ROUND_HALF_UP)
        # QST is calculated on subtotal (not on GST-inclusive amount)
        qst_amount = (subtotal * rates[TaxType.QST]).quantize(CENT, rounding=ROUND_HALF_UP)
        total_tax = gst_amount + qst_amount

    elif province == Province.ONTARIO:
        hst_amount = (subtotal * rates[TaxType.HST]).quantize(CENT, rounding=ROUND_HALF_UP)
        total_tax = hst_amount

    else:
        total_tax = Decimal("0.00")

    total = (subtotal + total_tax).quantize(CENT, rounding=ROUND_HALF_UP)

    logger.debug(
        "Tax calculated: province=%s subtotal=%s total_tax=%s total=%s",
        province, subtotal, total_tax, total,
    )

    return TaxBreakdown(
        subtotal=subtotal,
        gst_amount=gst_amount,
        qst_amount=qst_amount,
        hst_amount=hst_amount,
        total_tax=total_tax,
        total=total,
        province=province,
    )


def extract_tax_from_total(total_with_tax: Decimal, province: Province) -> TaxBreakdown:
    """Back-calculate tax components from a tax-inclusive total (reverse calculation).

    Useful for reconciling bank imports where only the total is known.

    Args:
        total_with_tax: Total amount including taxes.
        province: Province to apply reverse tax rules for.

    Returns:
        TaxBreakdown with extracted tax components.

    Raises:
        ValueError: If total is negative or province is unsupported.
    """
    if total_with_tax < Decimal("0"):
        raise ValueError(f"Total cannot be negative: {total_with_tax}")

    rates = _TAX_RATES.get(province)
    if rates is None:
        raise ValueError(f"Unsupported province: {province}")

    if province == Province.QUEBEC:
        rate = Decimal("1") + rates[TaxType.GST] + rates[TaxType.QST]
        subtotal = (total_with_tax / rate).quantize(CENT, rounding=ROUND_HALF_UP)
    elif province == Province.ONTARIO:
        rate = Decimal("1") + rates[TaxType.HST]
        subtotal = (total_with_tax / rate).quantize(CENT, rounding=ROUND_HALF_UP)
    else:
        subtotal = total_with_tax

    return calculate_tax(subtotal, province)
