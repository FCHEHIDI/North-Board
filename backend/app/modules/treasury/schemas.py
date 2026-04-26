"""Treasury Pydantic v2 schemas — request/response models for the API."""
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.treasury.models import (
    AccountType,
    ReconciliationStatus,
    TransactionType,
)


# ── Bank Account ──────────────────────────────────────────────────────────────

class BankAccountCreate(BaseModel):
    """Request schema for creating a bank account.

    Attributes:
        name: Display name for the account (must be unique per tenant).
        institution: Financial institution name.
        account_number_masked: Last 4 digits only for display.
        account_type: Account category.
        currency: ISO 4217 currency code (default CAD).
    """
    name: str = Field(..., min_length=1, max_length=255)
    institution: str = Field(..., min_length=1, max_length=128)
    account_number_masked: str | None = Field(default=None, max_length=32)
    account_type: AccountType
    currency: str = Field(default="CAD", pattern=r"^[A-Z]{3}$")


class BankAccountUpdate(BaseModel):
    """Partial update for a bank account.

    Attributes:
        name: New display name.
        is_active: Soft-disable/enable.
    """
    name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None


class BankAccountResponse(BaseModel):
    """Response schema for a bank account.

    Attributes:
        id: Account UUID.
        name: Display name.
        institution: Bank name.
        account_number_masked: Last 4 digits.
        account_type: Account category.
        currency: ISO 4217 code.
        current_balance: Latest balance (CAD or USD).
        is_active: Whether the account is active.
        last_import_at: Last time transactions were imported.
    """
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    name: str
    institution: str
    account_number_masked: str | None
    account_type: AccountType
    currency: str
    current_balance: Decimal
    is_active: bool
    last_import_at: datetime | None
    created_at: datetime


# ── Transactions ──────────────────────────────────────────────────────────────

class TransactionResponse(BaseModel):
    """Response schema for a single bank transaction.

    Attributes:
        id: Transaction UUID.
        account_id: Parent account UUID.
        transaction_date: Date the transaction occurred.
        amount: Positive decimal amount.
        transaction_type: debit (out) or credit (in).
        description: Bank-provided description.
        reference: Bank reference code (FITID for OFX).
        reconciliation_status: Current reconciliation state.
        detected_gst: Auto-detected GST amount.
        detected_qst: Auto-detected QST amount.
        detected_hst: Auto-detected HST amount.
    """
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    tenant_id: UUID
    transaction_date: date
    value_date: date | None
    amount: Decimal
    transaction_type: TransactionType
    description: str
    reference: str | None
    bank_memo: str | None
    reconciliation_status: ReconciliationStatus
    matched_invoice_id: UUID | None
    matched_payment_id: UUID | None
    detected_gst: Decimal | None
    detected_qst: Decimal | None
    detected_hst: Decimal | None
    created_at: datetime


class TransactionListResponse(BaseModel):
    """Paginated transaction list response.

    Attributes:
        items: Page of transactions.
        total: Total count matching filters.
        page: Current page number.
        page_size: Items per page.
        pages: Total number of pages.
    """
    items: list[TransactionResponse]
    total: int
    page: int
    page_size: int
    pages: int


class ReconcileRequest(BaseModel):
    """Request to manually reconcile a transaction.

    Attributes:
        matched_invoice_id: Optional invoice to link.
        matched_payment_id: Optional payment to link.
        status: Target reconciliation status (RECONCILED or EXCLUDED).
    """
    matched_invoice_id: UUID | None = None
    matched_payment_id: UUID | None = None
    status: ReconciliationStatus = ReconciliationStatus.RECONCILED


# ── Import Result ─────────────────────────────────────────────────────────────

class ImportResult(BaseModel):
    """Result of a bank statement import operation.

    Attributes:
        account_id: Account that was updated.
        imported: Number of new transactions imported.
        duplicates_skipped: Transactions already present.
        errors: Any rows that failed to parse.
        new_balance: Updated account balance.
    """
    account_id: UUID
    imported: int
    duplicates_skipped: int
    errors: list[str]
    new_balance: Decimal


# ── Dashboard ─────────────────────────────────────────────────────────────────

class TreasurySummary(BaseModel):
    """Treasury dashboard summary for DAF Cockpit.

    Attributes:
        total_cad_balance: Sum of all CAD account balances.
        total_usd_balance: Sum of all USD account balances.
        unreconciled_count: Number of transactions pending reconciliation.
        accounts: All active accounts with balances.
    """
    total_cad_balance: Decimal
    total_usd_balance: Decimal
    unreconciled_count: int
    accounts: list[BankAccountResponse]
