"""Invoicing Pydantic schemas — request/response validation."""
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.invoicing.models import InvoiceStatus, InvoiceType, Province


# ── Invoice Line ─────────────────────────────────────────────────────────────

class InvoiceLineCreate(BaseModel):
    """Request schema for creating an invoice line.

    Attributes:
        description: Line item description.
        quantity: Quantity (default 1).
        unit_price: Price per unit in CAD.
        tax_code: Optional tax exemption code.
        sort_order: Display order on invoice.
    """
    description: str = Field(..., min_length=1, max_length=500)
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    unit_price: Decimal = Field(..., ge=0, decimal_places=2)
    tax_code: str | None = Field(default=None, max_length=32)
    sort_order: int = Field(default=0, ge=0)

    @field_validator("unit_price", "quantity", mode="before")
    @classmethod
    def to_decimal(cls, v: object) -> Decimal:
        """Coerce numeric inputs to Decimal to avoid float precision issues.

        Args:
            v: Raw input value.

        Returns:
            Decimal representation.
        """
        return Decimal(str(v))

    @property
    def line_total(self) -> Decimal:
        """Compute line total from quantity × unit_price.

        Returns:
            Decimal line total rounded to 2 decimal places.
        """
        from decimal import ROUND_HALF_UP
        return (self.quantity * self.unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class InvoiceLineResponse(BaseModel):
    """Invoice line response schema."""
    id: UUID
    invoice_id: UUID
    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    tax_code: str | None
    sort_order: int

    model_config = {"from_attributes": True}


# ── Invoice ──────────────────────────────────────────────────────────────────

class InvoiceCreate(BaseModel):
    """Request schema for creating an invoice.

    Attributes:
        invoice_number: Unique number within the tenant.
        invoice_type: RECEIVABLE (client) or PAYABLE (supplier).
        province: QC or ON — determines tax rates applied.
        counterparty_name: Client or supplier name.
        counterparty_email: Optional email for sending.
        counterparty_address: Optional billing address.
        counterparty_tax_number: TPS/HST registration number.
        issue_date: Invoice date.
        due_date: Payment due date.
        lines: At least one line item required.
        notes: Client-visible notes.
        internal_notes: Internal notes (not shown on invoice).
    """
    invoice_number: str = Field(..., min_length=1, max_length=64)
    invoice_type: InvoiceType
    province: Province
    counterparty_name: str = Field(..., min_length=1, max_length=255)
    counterparty_email: str | None = Field(default=None, max_length=255)
    counterparty_address: str | None = None
    counterparty_tax_number: str | None = Field(default=None, max_length=64)
    issue_date: date
    due_date: date
    lines: list[InvoiceLineCreate] = Field(..., min_length=1)
    notes: str | None = None
    internal_notes: str | None = None
    currency: str = Field(default="CAD", pattern=r"^[A-Z]{3}$")

    @model_validator(mode="after")
    def due_after_issue(self) -> "InvoiceCreate":
        """Validate that due_date is not before issue_date.

        Returns:
            Self after validation.

        Raises:
            ValueError: If due_date is before issue_date.
        """
        if self.due_date < self.issue_date:
            raise ValueError("due_date must be on or after issue_date")
        return self


class InvoiceUpdate(BaseModel):
    """Partial update schema — all fields optional."""
    counterparty_name: str | None = Field(default=None, min_length=1, max_length=255)
    counterparty_email: str | None = None
    counterparty_address: str | None = None
    due_date: date | None = None
    notes: str | None = None
    internal_notes: str | None = None


class PaymentCreate(BaseModel):
    """Record a payment against an invoice.

    Attributes:
        amount: Payment amount in CAD. Must be > 0 and ≤ balance due.
        payment_date: Date payment was received/made.
        payment_method: wire, cheque, e-transfer, etc.
        reference: Bank reference number.
        notes: Optional notes.
    """
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    payment_date: date
    payment_method: str | None = Field(default=None, max_length=64)
    reference: str | None = Field(default=None, max_length=128)
    notes: str | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def to_decimal(cls, v: object) -> Decimal:
        """Coerce to Decimal.

        Args:
            v: Raw input.

        Returns:
            Decimal value.
        """
        return Decimal(str(v))


class PaymentResponse(BaseModel):
    """Payment response schema."""
    id: UUID
    invoice_id: UUID
    amount: Decimal
    payment_date: date
    payment_method: str | None
    reference: str | None
    notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class InvoiceResponse(BaseModel):
    """Full invoice response schema."""
    id: UUID
    tenant_id: UUID
    invoice_number: str
    invoice_type: InvoiceType
    status: InvoiceStatus
    province: Province
    counterparty_name: str
    counterparty_email: str | None
    counterparty_address: str | None
    counterparty_tax_number: str | None
    issue_date: date
    due_date: date
    paid_at: datetime | None
    subtotal: Decimal
    gst_amount: Decimal | None
    qst_amount: Decimal | None
    hst_amount: Decimal | None
    total_tax: Decimal
    total_amount: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    currency: str
    tax_snapshot: dict
    notes: str | None
    created_at: datetime
    updated_at: datetime
    lines: list[InvoiceLineResponse]
    payments: list[PaymentResponse]

    model_config = {"from_attributes": True}


class InvoiceListItem(BaseModel):
    """Lightweight invoice list schema — for paginated list responses."""
    id: UUID
    invoice_number: str
    invoice_type: InvoiceType
    status: InvoiceStatus
    province: Province
    counterparty_name: str
    issue_date: date
    due_date: date
    total_amount: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    currency: str

    model_config = {"from_attributes": True}


class InvoiceListResponse(BaseModel):
    """Paginated invoice list response."""
    items: list[InvoiceListItem]
    total: int
    page: int
    page_size: int
    pages: int


class AgingBucket(BaseModel):
    """Single bucket in a balance aging report."""
    label: str          # e.g. "0-30 days", "31-60 days"
    count: int
    total_amount: Decimal


class AgingReport(BaseModel):
    """Balance aging report — DSO/DPO analysis for the DAF cockpit."""
    invoice_type: InvoiceType
    as_of_date: date
    current: AgingBucket
    days_31_60: AgingBucket
    days_61_90: AgingBucket
    over_90: AgingBucket
    total_outstanding: Decimal
