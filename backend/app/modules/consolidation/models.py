"""Consolidation ORM models — entités légales et liens parent-enfant."""
import enum
from uuid import UUID, uuid4
from datetime import datetime

from sqlalchemy import (
    Boolean,
    Enum,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.db.session import Base


class ConsolidationMethod(str, enum.Enum):
    """Accounting method for including a subsidiary in the consolidated group."""
    FULL = "full"               # 100 % integration (majority-owned)
    PROPORTIONAL = "proportional"  # Pro-rata integration
    EQUITY = "equity"           # Equity method (< 20 % influence — memo only)


class EntityRelationship(Base):
    """Defines the parent-child hierarchy between tenant entities.

    A parent tenant aggregates the financial statements of its child tenants.
    The child's contribution is weighted by `ownership_pct`.

    Example:
        Holding Corp (tenant A) owns 100 % of Filiale QC (tenant B)
        and 60 % of Filiale ON (tenant C).
    """
    __tablename__ = "entity_relationships"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)

    # Parent entity
    parent_tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), nullable=False, index=True
    )
    parent_entity_name: Mapped[str] = mapped_column(String(256), nullable=False)

    # Child entity
    child_tenant_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), nullable=False, index=True
    )
    child_entity_name: Mapped[str] = mapped_column(String(256), nullable=False)

    # Consolidation parameters
    ownership_pct: Mapped[float] = mapped_column(nullable=False, default=1.0)
    method: Mapped[ConsolidationMethod] = mapped_column(
        Enum(ConsolidationMethod, name="consolidation_method_enum", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=ConsolidationMethod.FULL,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint(
            "parent_tenant_id", "child_tenant_id",
            name="uq_entity_relationship"
        ),
    )
