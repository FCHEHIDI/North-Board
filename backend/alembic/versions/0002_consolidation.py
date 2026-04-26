"""add entity_relationships table for multi-entity consolidation

Revision ID: 0002_consolidation
Revises: 0001_initial
Create Date: 2024-01-02 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision: str = "0002_consolidation"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE TYPE consolidation_method_enum AS ENUM ('full', 'proportional', 'equity')")

    op.create_table(
        "entity_relationships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("parent_tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parent_entity_name", sa.String(256), nullable=False),
        sa.Column("child_tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("child_entity_name", sa.String(256), nullable=False),
        sa.Column("ownership_pct", sa.Float, nullable=False, server_default="1.0"),
        sa.Column(
            "method",
            postgresql.ENUM("full", "proportional", "equity", name="consolidation_method_enum", create_type=False),
            nullable=False,
            server_default="full",
        ),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.UniqueConstraint(
            "parent_tenant_id", "child_tenant_id",
            name="uq_entity_relationship",
        ),
    )
    op.create_index("ix_entity_rel_parent", "entity_relationships", ["parent_tenant_id"])
    op.create_index("ix_entity_rel_child", "entity_relationships", ["child_tenant_id"])


def downgrade() -> None:
    op.drop_table("entity_relationships")
    op.execute("DROP TYPE IF EXISTS consolidation_method_enum")
