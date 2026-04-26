"""Consolidation schemas — groupe multi-entités et P&L consolidé."""
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, computed_field


# ── Entity relationship management ────────────────────────────────────────────

class EntityRelationshipCreate(BaseModel):
    """Create a parent → child consolidation link."""
    child_tenant_id: UUID
    child_entity_name: str = Field(min_length=1, max_length=256)
    parent_entity_name: str = Field(min_length=1, max_length=256)
    ownership_pct: float = Field(default=1.0, gt=0.0, le=1.0,
                                  description="Part détenue (0 < x ≤ 1.0)")
    method: str = Field(default="full", pattern="^(full|proportional|equity)$")
    notes: str | None = None


class EntityRelationshipResponse(BaseModel):
    """Full entity relationship record."""
    id: UUID
    parent_tenant_id: UUID
    parent_entity_name: str
    child_tenant_id: UUID
    child_entity_name: str
    ownership_pct: float
    method: str
    is_active: bool

    model_config = {"from_attributes": True}


# ── Consolidated P&L ──────────────────────────────────────────────────────────

class EntityContribution(BaseModel):
    """One entity's contribution to the consolidated P&L."""
    tenant_id: str
    entity_name: str
    ownership_pct: float
    currency: str

    # Raw (100 %) figures
    gross_revenue: Decimal
    gross_expenses: Decimal
    gross_net_income: Decimal

    # Consolidated (ownership-weighted) figures
    consolidated_revenue: Decimal
    consolidated_expenses: Decimal
    consolidated_net_income: Decimal

    # Tax position
    net_gst_owing: Decimal
    net_qst_owing: Decimal
    net_hst_owing: Decimal


class ConsolidatedPL(BaseModel):
    """Multi-entity consolidated income statement.

    Aggregates P&L across all active child tenants of a parent, applying
    each child's ownership percentage.

    Intercompany eliminations are NOT yet applied (future iteration).
    """
    parent_tenant_id: str
    period_start: str    # ISO date string
    period_end: str      # ISO date string
    generated_at: str
    currency: str = "CAD"

    entities: list[EntityContribution]

    @computed_field  # type: ignore[misc]
    @property
    def total_consolidated_revenue(self) -> Decimal:
        return sum((e.consolidated_revenue for e in self.entities), Decimal("0"))

    @computed_field  # type: ignore[misc]
    @property
    def total_consolidated_expenses(self) -> Decimal:
        return sum((e.consolidated_expenses for e in self.entities), Decimal("0"))

    @computed_field  # type: ignore[misc]
    @property
    def total_consolidated_net_income(self) -> Decimal:
        return sum((e.consolidated_net_income for e in self.entities), Decimal("0"))

    @computed_field  # type: ignore[misc]
    @property
    def total_gst_owing(self) -> Decimal:
        return sum((e.net_gst_owing for e in self.entities), Decimal("0"))

    @computed_field  # type: ignore[misc]
    @property
    def total_qst_owing(self) -> Decimal:
        return sum((e.net_qst_owing for e in self.entities), Decimal("0"))

    @computed_field  # type: ignore[misc]
    @property
    def total_hst_owing(self) -> Decimal:
        return sum((e.net_hst_owing for e in self.entities), Decimal("0"))
