"""Invoicing ORM models — SQLAlchemy 2.0 mapped dataclasses."""
import enum
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from datetime import datetime, date

from app.core.db.session import Base


class InvoiceStatus(str, enum.Enum):
    """Invoice lifecycle states — values must match DB invoicestatus enum (uppercase)."""
    DRAFT = "DRAFT"
    SENT = "SENT"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    PAID = "PAID"
    OVERDUE = "OVERDUE"
    CANCELLED = "CANCELLED"
    CREDITED = "CREDITED"


class InvoiceType(str, enum.Enum):
    """Invoice direction."""
    RECEIVABLE = "receivable"   # Client invoice — accounts receivable (AR)
    PAYABLE = "payable"         # Supplier invoice — accounts payable (AP)


class Province(str, enum.Enum):
    """Tax province."""
    QC = "QC"
    ON = "ON"


class Invoice(Base):
    """Invoice entity — supports AR (client) and AP (supplier) invoices.

    Taxes are stored as computed snapshots at creation time to preserve
    the rate that was in effect — critical for CRA/RQ audit compliance.
    """
    __tablename__ = "invoices"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    invoice_type: Mapped[InvoiceType] = mapped_column(
        Enum(InvoiceType, name="invoicetype", create_type=False, values_callable=lambda obj: [e.value for e in obj]), nullable=False
    )
    status: Mapped[InvoiceStatus] = mapped_column(
        Enum(InvoiceStatus, name="invoicestatus", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=InvoiceStatus.DRAFT,
    )
    province: Mapped[Province] = mapped_column(
        Enum(Province, name="province", create_type=False, values_callable=lambda obj: [e.value for e in obj]), nullable=False
    )

    # Counterparty
    counterparty_name: Mapped[str] = mapped_column(String(255), nullable=False)
    counterparty_email: Mapped[str | None] = mapped_column(String(255))
    counterparty_address: Mapped[str | None] = mapped_column(Text)
    counterparty_tax_number: Mapped[str | None] = mapped_column(String(64))  # TPS/HST registration

    # Dates
    issue_date: Mapped[date] = mapped_column(nullable=False)
    due_date: Mapped[date] = mapped_column(nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column()

    # Amounts — Numeric(15,2) for CAD precision
    subtotal: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    gst_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))   # QC
    qst_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))   # QC
    hst_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))   # ON
    total_tax: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False, default=Decimal("0"))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CAD")

    # Tax snapshots — rates at time of creation (immutable for audit)
    tax_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    # Notes
    notes: Mapped[str | None] = mapped_column(Text)
    internal_notes: Mapped[str | None] = mapped_column(Text)

    # Audit
    created_by: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    # Relationships
    lines: Mapped[list["InvoiceLine"]] = relationship(
        "InvoiceLine", back_populates="invoice", cascade="all, delete-orphan"
    )
    payments: Mapped[list["InvoicePayment"]] = relationship(
        "InvoicePayment", back_populates="invoice", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "invoice_number", name="uq_invoice_number_per_tenant"),
        CheckConstraint("subtotal >= 0", name="ck_invoice_subtotal_positive"),
        CheckConstraint("total_amount >= 0", name="ck_invoice_total_positive"),
        CheckConstraint("amount_paid >= 0", name="ck_invoice_amount_paid_positive"),
        Index("ix_invoices_tenant_status", "tenant_id", "status"),
        Index("ix_invoices_tenant_due", "tenant_id", "due_date"),
        Index("ix_invoices_tenant_type", "tenant_id", "invoice_type"),
    )

    @property
    def balance_due(self) -> Decimal:
        """Remaining amount to be paid.

        Returns:
            Decimal balance (total_amount - amount_paid).
        """
        return self.total_amount - self.amount_paid

    @property
    def is_overdue(self) -> bool:
        """Check if invoice is past due date and not fully paid.

        Returns:
            True if due_date has passed and invoice is not paid/cancelled.
        """
        from datetime import date as date_cls
        return (
            self.due_date < date_cls.today()
            and self.status not in (InvoiceStatus.PAID, InvoiceStatus.CANCELLED, InvoiceStatus.CREDITED)
        )


class InvoiceLine(Base):
    """Individual line item on an invoice."""
    __tablename__ = "invoice_lines"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    invoice_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, default=Decimal("1"))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    tax_code: Mapped[str | None] = mapped_column(String(32))  # e.g. "GST+QST", "HST", "EXEMPT"
    sort_order: Mapped[int] = mapped_column(nullable=False, default=0)

    invoice: Mapped["Invoice"] = relationship("Invoice", back_populates="lines")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_line_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_line_unit_price_non_negative"),
        Index("ix_invoice_lines_invoice_id", "invoice_id"),
    )


class InvoicePayment(Base):
    """Partial or full payment recorded against an invoice."""
    __tablename__ = "invoice_payments"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    invoice_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    payment_date: Mapped[date] = mapped_column(nullable=False)
    payment_method: Mapped[str | None] = mapped_column(String(64))  # wire, cheque, e-transfer
    reference: Mapped[str | None] = mapped_column(String(128))       # Bank reference
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    invoice: Mapped["Invoice"] = relationship("Invoice", back_populates="payments")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_amount_positive"),
        Index("ix_payments_invoice_id", "invoice_id"),
    )
