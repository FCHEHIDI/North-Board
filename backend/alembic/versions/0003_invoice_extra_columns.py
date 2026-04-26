"""add extra columns to invoices table

Revision ID: 0003_invoice_extra_columns
Revises: 0002_consolidation
Create Date: 2024-01-03 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_invoice_extra_columns"
down_revision: Union[str, None] = "0002_consolidation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("invoices", sa.Column("counterparty_address", sa.Text, nullable=True))
    op.add_column("invoices", sa.Column("counterparty_tax_number", sa.String(64), nullable=True))
    op.add_column("invoices", sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("invoices", sa.Column("gst_amount", sa.Numeric(15, 2), nullable=True))
    op.add_column("invoices", sa.Column("qst_amount", sa.Numeric(15, 2), nullable=True))
    op.add_column("invoices", sa.Column("hst_amount", sa.Numeric(15, 2), nullable=True))
    op.add_column("invoices", sa.Column("internal_notes", sa.Text, nullable=True))


def downgrade() -> None:
    op.drop_column("invoices", "internal_notes")
    op.drop_column("invoices", "hst_amount")
    op.drop_column("invoices", "qst_amount")
    op.drop_column("invoices", "gst_amount")
    op.drop_column("invoices", "paid_at")
    op.drop_column("invoices", "counterparty_tax_number")
    op.drop_column("invoices", "counterparty_address")
