"""Treasury ORM models — bank accounts, transactions, reconciliation."""
import enum
from decimal import Decimal
from uuid import UUID, uuid4
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Boolean,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.core.db.session import Base


class AccountType(str, enum.Enum):
    """Bank account type — values match DB accounttype enum."""
    CHEQUING = "chequing"
    SAVINGS = "savings"
    CREDIT_LINE = "credit_line"
    CREDIT_CARD = "credit_card"


class TransactionType(str, enum.Enum):
    """Bank transaction direction."""
    DEBIT = "debit"      # Money out
    CREDIT = "credit"    # Money in


class ReconciliationStatus(str, enum.Enum):
    """Bank transaction reconciliation status."""
    UNRECONCILED = "unreconciled"
    MATCHED = "matched"         # Auto-matched to an invoice/payment
    RECONCILED = "reconciled"   # Manually confirmed
    EXCLUDED = "excluded"       # Intentionally ignored (e.g. internal transfers)


class BankAccount(Base):
    """Tenant bank account — supports CAD and USD."""
    __tablename__ = "bank_accounts"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    institution: Mapped[str] = mapped_column(String(128), nullable=False)  # e.g. "Desjardins"
    account_number_masked: Mapped[str | None] = mapped_column(String(32))   # Last 4 digits only
    account_type: Mapped[AccountType] = mapped_column(
        Enum(AccountType, name="accounttype", create_type=False, values_callable=lambda obj: [e.value for e in obj]), nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CAD")
    current_balance: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False, default=Decimal("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_import_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    transactions: Mapped[list["BankTransaction"]] = relationship(
        "BankTransaction", back_populates="account", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_account_name_per_tenant"),
        Index("ix_bank_accounts_tenant", "tenant_id"),
    )


class BankTransaction(Base):
    """Imported bank transaction — raw data + reconciliation state."""
    __tablename__ = "bank_transactions"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False
    )
    tenant_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)

    # From bank file
    transaction_date: Mapped[date] = mapped_column(nullable=False)
    value_date: Mapped[date | None] = mapped_column()
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    transaction_type: Mapped[TransactionType] = mapped_column(
        Enum(TransactionType, name="transactiontype", create_type=False, values_callable=lambda obj: [e.value for e in obj]), nullable=False
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(255))     # Bank reference/FITID
    bank_memo: Mapped[str | None] = mapped_column(Text)

    # Reconciliation
    reconciliation_status: Mapped[ReconciliationStatus] = mapped_column(
        Enum(ReconciliationStatus, name="reconciliationstatus", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=ReconciliationStatus.UNRECONCILED,
    )
    matched_invoice_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    matched_payment_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    reconciled_by: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    reconciled_at: Mapped[datetime | None] = mapped_column()

    # Tax auto-detection
    detected_gst: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    detected_qst: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    detected_hst: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))

    # Dedup key — prevent double-import
    import_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    raw_data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    account: Mapped["BankAccount"] = relationship("BankAccount", back_populates="transactions")

    __table_args__ = (
        UniqueConstraint("account_id", "import_hash", name="uq_transaction_dedup"),
        CheckConstraint("amount > 0", name="ck_transaction_amount_positive"),
        Index("ix_transactions_account_date", "account_id", "transaction_date"),
        Index("ix_transactions_tenant_date", "tenant_id", "transaction_date"),
        Index("ix_transactions_reconciliation", "tenant_id", "reconciliation_status"),
    )
