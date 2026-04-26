"""
Tests for the Tax Engine (QC and ON provinces).

Covers:
- Forward calculation: subtotal → GST/QST/HST/total
- Reverse extraction: TTC → taxes breakdown
- Decimal precision (no float drift)
- Edge cases: zero amount, rounding
"""
import pytest
from decimal import Decimal

from app.modules.tax.engine import calculate_tax, extract_tax_from_total


class TestCalculateTaxQC:
    """GST 5 % + QST 9.975 % applied to subtotal."""

    def test_basic_100_cad(self) -> None:
        result = calculate_tax(Decimal("100.00"), "QC")
        assert result.subtotal == Decimal("100.00")
        assert result.gst_amount == Decimal("5.00")
        assert result.qst_amount == Decimal("9.98")   # 9.975 rounded HALF_UP
        assert result.hst_amount is None
        assert result.total_tax == result.gst_amount + result.qst_amount
        assert result.total == Decimal("100.00") + result.total_tax
        assert result.province == "QC"

    def test_exact_qst_rounding(self) -> None:
        """$1.00 × 9.975 % = $0.09975 → rounds to $0.10 (HALF_UP)."""
        result = calculate_tax(Decimal("1.00"), "QC")
        assert result.qst_amount == Decimal("0.10")

    def test_zero_amount(self) -> None:
        result = calculate_tax(Decimal("0.00"), "QC")
        assert result.total == Decimal("0.00")
        assert result.total_tax == Decimal("0.00")

    def test_large_amount(self) -> None:
        result = calculate_tax(Decimal("1_000_000.00"), "QC")
        assert result.gst_amount == Decimal("50000.00")
        assert result.total == Decimal("1_000_000.00") + result.total_tax


class TestCalculateTaxON:
    """HST 13 % on subtotal; GST and QST must be zero."""

    def test_basic_100_cad(self) -> None:
        result = calculate_tax(Decimal("100.00"), "ON")
        assert result.hst_amount == Decimal("13.00")
        assert result.gst_amount is None
        assert result.qst_amount is None
        assert result.total == Decimal("113.00")
        assert result.province == "ON"

    def test_zero_amount(self) -> None:
        result = calculate_tax(Decimal("0.00"), "ON")
        assert result.hst_amount == Decimal("0.00")
        assert result.total == Decimal("0.00")


class TestExtractTaxQC:
    """Reverse: given TTC (inclusive), extract GST + QST."""

    def test_reverse_from_114_98(self) -> None:
        """$100 + $5.00 GST + $9.975 QST ≈ $114.975 → TTC is $114.98."""
        total = Decimal("114.98")
        result = extract_tax_from_total(total, "QC")
        # Subtotal should reconstruct close to $100 (within rounding)
        assert result.subtotal >= Decimal("99.98")
        assert result.subtotal <= Decimal("100.01")
        assert result.gst_amount > Decimal("0")
        assert result.qst_amount > Decimal("0")
        assert result.hst_amount is None

    def test_reverse_roundtrip_qc(self) -> None:
        """Forward then reverse should be a near-identity within $0.02 rounding."""
        subtotal = Decimal("250.00")
        fwd = calculate_tax(subtotal, "QC")
        rev = extract_tax_from_total(fwd.total, "QC")
        assert abs(rev.subtotal - subtotal) <= Decimal("0.02")
        assert abs(rev.gst_amount - fwd.gst_amount) <= Decimal("0.02")

    def test_reverse_roundtrip_on(self) -> None:
        subtotal = Decimal("500.00")
        fwd = calculate_tax(subtotal, "ON")
        rev = extract_tax_from_total(fwd.total, "ON")
        assert abs(rev.subtotal - subtotal) <= Decimal("0.02")
        assert abs(rev.hst_amount - fwd.hst_amount) <= Decimal("0.02")


class TestExtractTaxON:
    """Reverse: given TTC, extract HST."""

    def test_basic_113(self) -> None:
        result = extract_tax_from_total(Decimal("113.00"), "ON")
        assert result.subtotal == Decimal("100.00")
        assert result.hst_amount == Decimal("13.00")
        assert result.gst_amount is None
        assert result.qst_amount is None
