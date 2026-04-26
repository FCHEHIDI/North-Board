"""initial schema — invoicing, treasury, budget

Revision ID: 0001_initial
Revises: 
Create Date: 2024-01-01 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── invoices ─────────────────────────────────────────────────────────────
    op.create_table(
        "invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_number", sa.String(64), nullable=False),
        sa.Column("invoice_type", sa.Enum("receivable", "payable", name="invoicetype"), nullable=False),
        sa.Column("status", sa.Enum("DRAFT", "SENT", "PARTIALLY_PAID", "PAID", "OVERDUE", "CANCELLED", name="invoicestatus"), nullable=False, server_default="DRAFT"),
        sa.Column("province", sa.Enum("QC", "ON", name="province"), nullable=False),
        sa.Column("counterparty_name", sa.String(256), nullable=False),
        sa.Column("counterparty_email", sa.String(320), nullable=True),
        sa.Column("issue_date", sa.Date, nullable=False),
        sa.Column("due_date", sa.Date, nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="CAD"),
        sa.Column("subtotal", sa.Numeric(18, 2), nullable=False),
        sa.Column("tax_snapshot", postgresql.JSONB, nullable=False),
        sa.Column("total_tax", sa.Numeric(18, 2), nullable=False),
        sa.Column("total_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("amount_paid", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "invoice_number", name="uq_invoice_number_per_tenant"),
    )
    op.create_index("ix_invoices_tenant_id", "invoices", ["tenant_id"])
    op.create_index("ix_invoices_status", "invoices", ["status"])
    op.create_index("ix_invoices_due_date", "invoices", ["due_date"])

    # ── invoice_lines ─────────────────────────────────────────────────────────
    op.create_table(
        "invoice_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("description", sa.String(512), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 4), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("line_total", sa.Numeric(18, 2), nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False, server_default="0"),
    )
    op.create_index("ix_invoice_lines_invoice_id", "invoice_lines", ["invoice_id"])

    # ── invoice_payments ──────────────────────────────────────────────────────
    op.create_table(
        "invoice_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("payment_date", sa.Date, nullable=False),
        sa.Column("payment_method", sa.String(64), nullable=True),
        sa.Column("reference", sa.String(128), nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_invoice_payments_invoice_id", "invoice_payments", ["invoice_id"])

    # ── bank_accounts ─────────────────────────────────────────────────────────
    op.create_table(
        "bank_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("institution", sa.String(128), nullable=False),
        sa.Column("account_number_masked", sa.String(32), nullable=True),
        sa.Column("account_type", sa.Enum("chequing", "savings", "credit_line", "credit_card", name="accounttype"), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="CAD"),
        sa.Column("current_balance", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("last_import_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_bank_accounts_tenant_id", "bank_accounts", ["tenant_id"])

    # ── bank_transactions ─────────────────────────────────────────────────────
    op.create_table(
        "bank_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("transaction_date", sa.Date, nullable=False),
        sa.Column("value_date", sa.Date, nullable=True),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("transaction_type", sa.Enum("debit", "credit", name="transactiontype"), nullable=False),
        sa.Column("description", sa.String(512), nullable=False),
        sa.Column("reference", sa.String(128), nullable=True),
        sa.Column("bank_memo", sa.Text, nullable=True),
        sa.Column("reconciliation_status", sa.Enum("unreconciled", "reconciled", "ignored", name="reconciliationstatus"), nullable=False, server_default="unreconciled"),
        sa.Column("matched_invoice_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("matched_payment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reconciled_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("detected_gst", sa.Numeric(18, 2), nullable=True),
        sa.Column("detected_qst", sa.Numeric(18, 2), nullable=True),
        sa.Column("detected_hst", sa.Numeric(18, 2), nullable=True),
        sa.Column("import_hash", sa.String(64), nullable=False),
        sa.Column("raw_data", postgresql.JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("account_id", "import_hash", name="uq_bank_transaction_hash"),
        sa.CheckConstraint("amount > 0", name="ck_bank_transaction_positive_amount"),
    )
    op.create_index("ix_bank_transactions_account_id", "bank_transactions", ["account_id"])
    op.create_index("ix_bank_transactions_tenant_id", "bank_transactions", ["tenant_id"])
    op.create_index("ix_bank_transactions_reconciliation_status", "bank_transactions", ["reconciliation_status"])

    # ── budgets ───────────────────────────────────────────────────────────────
    op.create_table(
        "budgets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("fiscal_year", sa.Integer, nullable=False),
        sa.Column("period_type", sa.Enum("monthly", "quarterly", "annual", name="budgetperiodtype"), nullable=False),
        sa.Column("status", sa.Enum("draft", "approved", "closed", name="budgetstatus"), nullable=False, server_default="draft"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="CAD"),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_budgets_tenant_id", "budgets", ["tenant_id"])
    op.create_index("ix_budgets_fiscal_year", "budgets", ["fiscal_year"])

    # ── budget_lines ──────────────────────────────────────────────────────────
    op.create_table(
        "budget_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("budget_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("budgets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category", sa.Enum(
            "revenue_sales", "revenue_services",
            "expense_salaries", "expense_rent", "expense_marketing",
            "expense_it", "expense_professional", "expense_travel",
            "expense_supplies", "expense_other", "expense_interest",
            "expense_depreciation", "expense_taxes",
            name="budgetcategory",
        ), nullable=False),
        sa.Column("period_number", sa.Integer, nullable=False),
        sa.Column("planned_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("actual_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.UniqueConstraint("budget_id", "category", "period_number", name="uq_budget_line"),
        sa.CheckConstraint("period_number >= 1 AND period_number <= 12", name="ck_period_number_range"),
    )
    op.create_index("ix_budget_lines_budget_id", "budget_lines", ["budget_id"])


def downgrade() -> None:
    op.drop_table("budget_lines")
    op.drop_table("budgets")
    op.drop_table("bank_transactions")
    op.drop_table("bank_accounts")
    op.drop_table("invoice_payments")
    op.drop_table("invoice_lines")
    op.drop_table("invoices")

    for enum_name in [
        "budgetcategory", "budgetstatus", "budgetperiodtype",
        "reconciliationstatus", "transactiontype", "accounttype",
        "province", "invoicetype", "invoicestatus",
    ]:
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")
