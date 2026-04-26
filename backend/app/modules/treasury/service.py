"""Treasury service — bank account management, import, reconciliation."""
import logging
from datetime import datetime, UTC
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events.bus import DomainEvent, EventBus
from app.modules.treasury.models import (
    AccountType,
    BankAccount,
    BankTransaction,
    ReconciliationStatus,
    TransactionType,
)
from app.modules.treasury.parser import ParsedTransaction, parse_bank_file
from app.modules.treasury.schemas import (
    BankAccountCreate,
    BankAccountUpdate,
    ImportResult,
    ReconcileRequest,
    TreasurySummary,
)

logger = logging.getLogger(__name__)


class AccountNotFoundError(Exception):
    """Raised when a bank account cannot be found for the given tenant."""
    pass


class TransactionNotFoundError(Exception):
    """Raised when a transaction cannot be found."""
    pass


class TreasuryService:
    """Business logic for treasury management.

    All operations are scoped to a tenant_id.
    """

    def __init__(self, db: AsyncSession, event_bus: EventBus, tenant_id: str) -> None:
        """Initialize the service.

        Args:
            db: Async SQLAlchemy session.
            event_bus: Application event bus.
            tenant_id: Current tenant UUID string.
        """
        self._db = db
        self._bus = event_bus
        self._tenant_id = UUID(tenant_id)

    # ── Bank Accounts ─────────────────────────────────────────────────────────

    async def create_account(self, data: BankAccountCreate) -> BankAccount:
        """Create a new bank account for the tenant.

        Args:
            data: Account creation payload.

        Returns:
            Persisted BankAccount.
        """
        account = BankAccount(
            id=uuid4(),
            tenant_id=self._tenant_id,
            name=data.name,
            institution=data.institution,
            account_number_masked=data.account_number_masked,
            account_type=data.account_type,
            currency=data.currency,
            current_balance=Decimal("0"),
            is_active=True,
        )
        self._db.add(account)
        await self._db.flush()

        logger.info("Bank account created: id=%s name=%s tenant=%s", account.id, account.name, self._tenant_id)
        return account

    async def get_account(self, account_id: UUID) -> BankAccount:
        """Fetch a bank account.

        Args:
            account_id: Account UUID.

        Returns:
            BankAccount ORM instance.

        Raises:
            AccountNotFoundError: If not found for this tenant.
        """
        stmt = select(BankAccount).where(
            BankAccount.id == account_id,
            BankAccount.tenant_id == self._tenant_id,
        )
        result = await self._db.execute(stmt)
        account = result.scalar_one_or_none()
        if account is None:
            raise AccountNotFoundError(f"Account {account_id} not found")
        return account

    async def list_accounts(self, active_only: bool = True) -> list[BankAccount]:
        """List bank accounts for the tenant.

        Args:
            active_only: If True, only return active accounts.

        Returns:
            List of BankAccount instances.
        """
        stmt = select(BankAccount).where(BankAccount.tenant_id == self._tenant_id)
        if active_only:
            stmt = stmt.where(BankAccount.is_active.is_(True))
        stmt = stmt.order_by(BankAccount.name)
        result = await self._db.execute(stmt)
        return list(result.scalars().all())

    async def update_account(self, account_id: UUID, data: BankAccountUpdate) -> BankAccount:
        """Update a bank account.

        Args:
            account_id: Account UUID.
            data: Update payload.

        Returns:
            Updated BankAccount.
        """
        account = await self.get_account(account_id)
        for field, value in data.model_dump(exclude_none=True).items():
            setattr(account, field, value)
        await self._db.flush()
        return account

    # ── Import ────────────────────────────────────────────────────────────────

    async def import_transactions(
        self, account_id: UUID, file_content: str
    ) -> ImportResult:
        """Import bank transactions from OFX or CSV file content.

        Deduplication: transactions already imported (matching import_hash) are skipped.
        Balance: account.current_balance is updated to the net of all imported transactions.

        Args:
            account_id: Target bank account UUID.
            file_content: Raw OFX or CSV file content.

        Returns:
            ImportResult with counts and updated balance.

        Raises:
            AccountNotFoundError: If account not found.
            ValueError: If file cannot be parsed.
        """
        account = await self.get_account(account_id)

        parsed = parse_bank_file(file_content)
        logger.info("Parsed %d transactions from file for account %s", len(parsed), account_id)

        # Fetch existing hashes to skip duplicates
        existing_hashes_stmt = select(BankTransaction.import_hash).where(
            BankTransaction.account_id == account_id
        )
        existing_result = await self._db.execute(existing_hashes_stmt)
        existing_hashes: set[str] = {row[0] for row in existing_result.all()}

        imported = 0
        duplicates = 0
        errors: list[str] = []
        balance_delta = Decimal("0")

        for txn in parsed:
            if txn.import_hash in existing_hashes:
                duplicates += 1
                continue

            try:
                transaction = BankTransaction(
                    id=uuid4(),
                    account_id=account_id,
                    tenant_id=self._tenant_id,
                    transaction_date=txn.transaction_date,
                    value_date=txn.value_date,
                    amount=txn.amount,
                    transaction_type=TransactionType(txn.transaction_type),
                    description=txn.description,
                    reference=txn.reference,
                    bank_memo=txn.bank_memo,
                    reconciliation_status=ReconciliationStatus.UNRECONCILED,
                    import_hash=txn.import_hash,
                    raw_data=txn.raw_data,
                )
                self._db.add(transaction)
                existing_hashes.add(txn.import_hash)
                imported += 1

                if txn.transaction_type == "credit":
                    balance_delta += txn.amount
                else:
                    balance_delta -= txn.amount

            except Exception as exc:
                errors.append(f"{txn.transaction_date} {txn.description}: {exc}")
                logger.warning("Failed to import transaction: %s", exc)

        # Update account balance and last import timestamp
        if imported > 0:
            account.current_balance += balance_delta
            account.last_import_at = datetime.now(UTC)

        await self._db.flush()

        await self._bus.publish(DomainEvent(
            event_type="treasury.transactions_imported",
            tenant_id=str(self._tenant_id),
            payload={
                "account_id": str(account_id),
                "imported": imported,
                "duplicates_skipped": duplicates,
                "new_balance": str(account.current_balance),
            },
        ))

        return ImportResult(
            account_id=account_id,
            imported=imported,
            duplicates_skipped=duplicates,
            errors=errors,
            new_balance=account.current_balance,
        )

    # ── Transactions ──────────────────────────────────────────────────────────

    async def list_transactions(
        self,
        account_id: UUID | None = None,
        reconciliation_status: ReconciliationStatus | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[BankTransaction], int]:
        """List transactions for the tenant with optional filters.

        Args:
            account_id: Filter to a specific account.
            reconciliation_status: Filter by reconciliation state.
            page: 1-based page number.
            page_size: Items per page.

        Returns:
            Tuple of (transactions, total count).
        """
        page_size = min(page_size, 100)
        offset = (page - 1) * page_size

        base = select(BankTransaction).where(BankTransaction.tenant_id == self._tenant_id)
        count_base = select(func.count()).select_from(BankTransaction).where(
            BankTransaction.tenant_id == self._tenant_id
        )

        if account_id:
            base = base.where(BankTransaction.account_id == account_id)
            count_base = count_base.where(BankTransaction.account_id == account_id)
        if reconciliation_status:
            base = base.where(BankTransaction.reconciliation_status == reconciliation_status)
            count_base = count_base.where(BankTransaction.reconciliation_status == reconciliation_status)

        base = base.order_by(BankTransaction.transaction_date.desc()).offset(offset).limit(page_size)

        total = (await self._db.execute(count_base)).scalar_one()
        transactions = list((await self._db.execute(base)).scalars().all())

        return transactions, total

    async def reconcile_transaction(
        self, transaction_id: UUID, data: ReconcileRequest, user_id: str | None = None
    ) -> BankTransaction:
        """Manually reconcile a bank transaction.

        Args:
            transaction_id: Transaction UUID.
            data: Reconciliation details.
            user_id: User performing reconciliation.

        Returns:
            Updated BankTransaction.

        Raises:
            TransactionNotFoundError: If not found.
        """
        stmt = select(BankTransaction).where(
            BankTransaction.id == transaction_id,
            BankTransaction.tenant_id == self._tenant_id,
        )
        result = await self._db.execute(stmt)
        txn = result.scalar_one_or_none()
        if txn is None:
            raise TransactionNotFoundError(f"Transaction {transaction_id} not found")

        txn.reconciliation_status = data.status
        txn.matched_invoice_id = data.matched_invoice_id
        txn.matched_payment_id = data.matched_payment_id
        txn.reconciled_by = UUID(user_id) if user_id else None
        txn.reconciled_at = datetime.now(UTC)

        await self._db.flush()
        return txn

    # ── Dashboard ─────────────────────────────────────────────────────────────

    async def get_summary(self) -> TreasurySummary:
        """Compute treasury dashboard summary.

        Returns:
            TreasurySummary with total balances and unreconciled count.
        """
        accounts = await self.list_accounts(active_only=True)

        total_cad = sum(
            (a.current_balance for a in accounts if a.currency == "CAD"),
            Decimal("0"),
        )
        total_usd = sum(
            (a.current_balance for a in accounts if a.currency == "USD"),
            Decimal("0"),
        )

        unreconciled_stmt = select(func.count()).select_from(BankTransaction).where(
            BankTransaction.tenant_id == self._tenant_id,
            BankTransaction.reconciliation_status == ReconciliationStatus.UNRECONCILED,
        )
        unreconciled_count = (await self._db.execute(unreconciled_stmt)).scalar_one()

        from app.modules.treasury.schemas import BankAccountResponse
        return TreasurySummary(
            total_cad_balance=total_cad,
            total_usd_balance=total_usd,
            unreconciled_count=unreconciled_count,
            accounts=[BankAccountResponse.model_validate(a) for a in accounts],
        )
