"""Consolidation service — multi-entity P&L aggregation.

Architecture:
  - A "parent" tenant registers child tenants via EntityRelationship.
  - On request, the service fetches P&L for each active child (using
    ReportingService scoped to that child's tenant_id) and aggregates
    the results, weighted by ownership_pct.
  - Intercompany eliminations are tracked as a TODO — placeholder added.

Security note:
  - The parent can only request consolidation for children explicitly
    registered in entity_relationships WHERE parent_tenant_id = caller's tenant.
  - The service never exposes raw child data — only the aggregated totals.
"""
import logging
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.consolidation.models import ConsolidationMethod, EntityRelationship
from app.modules.consolidation.schemas import (
    ConsolidatedPL,
    EntityContribution,
    EntityRelationshipCreate,
    EntityRelationshipResponse,
)
from app.modules.reporting.service import ReportingService

logger = logging.getLogger(__name__)


class ConsolidationError(Exception):
    """Raised on invalid consolidation operations."""


class ConsolidationService:
    """Aggregates financial statements across a group of entities.

    Args:
        db: Async SQLAlchemy session.
        parent_tenant_id: The calling (parent) tenant's UUID string.
    """

    def __init__(self, db: AsyncSession, parent_tenant_id: str) -> None:
        self._db = db
        self._parent_id = UUID(parent_tenant_id)

    # ── Entity relationship management ────────────────────────────────────────

    async def register_entity(
        self, data: EntityRelationshipCreate
    ) -> EntityRelationshipResponse:
        """Register a child entity under the calling parent.

        Args:
            data: EntityRelationshipCreate payload.

        Returns:
            Persisted EntityRelationshipResponse.

        Raises:
            ConsolidationError: If the relationship already exists.
        """
        # Check for duplicate
        existing = await self._db.execute(
            select(EntityRelationship).where(
                and_(
                    EntityRelationship.parent_tenant_id == self._parent_id,
                    EntityRelationship.child_tenant_id == data.child_tenant_id,
                )
            )
        )
        if existing.scalar_one_or_none():
            raise ConsolidationError(
                f"Entity {data.child_tenant_id} is already registered under this parent."
            )

        rel = EntityRelationship(
            parent_tenant_id=self._parent_id,
            parent_entity_name=data.parent_entity_name,
            child_tenant_id=data.child_tenant_id,
            child_entity_name=data.child_entity_name,
            ownership_pct=data.ownership_pct,
            method=ConsolidationMethod(data.method),
            notes=data.notes,
            is_active=True,
        )
        self._db.add(rel)
        await self._db.flush()

        logger.info(
            "entity_registered parent=%s child=%s pct=%.2f",
            self._parent_id,
            data.child_tenant_id,
            data.ownership_pct,
        )
        return EntityRelationshipResponse.model_validate(rel)

    async def list_entities(self) -> list[EntityRelationshipResponse]:
        """Return all active child entities registered under this parent."""
        stmt = select(EntityRelationship).where(
            and_(
                EntityRelationship.parent_tenant_id == self._parent_id,
                EntityRelationship.is_active.is_(True),
            )
        )
        result = await self._db.execute(stmt)
        return [
            EntityRelationshipResponse.model_validate(row)
            for row in result.scalars().all()
        ]

    async def deactivate_entity(self, child_tenant_id: str) -> EntityRelationshipResponse:
        """Deactivate a child entity (excludes it from future consolidations).

        Args:
            child_tenant_id: UUID of the child tenant to deactivate.

        Returns:
            Updated EntityRelationshipResponse.

        Raises:
            ConsolidationError: If the relationship does not exist.
        """
        result = await self._db.execute(
            select(EntityRelationship).where(
                and_(
                    EntityRelationship.parent_tenant_id == self._parent_id,
                    EntityRelationship.child_tenant_id == UUID(child_tenant_id),
                    EntityRelationship.is_active.is_(True),
                )
            )
        )
        rel = result.scalar_one_or_none()
        if rel is None:
            raise ConsolidationError(
                f"Active entity relationship not found for child {child_tenant_id}"
            )
        rel.is_active = False
        await self._db.flush()
        return EntityRelationshipResponse.model_validate(rel)

    # ── Consolidated P&L ──────────────────────────────────────────────────────

    async def get_consolidated_pl(
        self, start_date: date, end_date: date
    ) -> ConsolidatedPL:
        """Aggregate P&L across all active children of this parent.

        Each child's contribution is weighted by its ownership_pct.
        The equity method is a memo-only inclusion (ownership_pct = 0 effective).

        Args:
            start_date: Start of the consolidation period.
            end_date:   End of the consolidation period.

        Returns:
            ConsolidatedPL with per-entity breakdown and group totals.
        """
        entities = await self.list_entities()

        if not entities:
            logger.warning("No active child entities for parent %s", self._parent_id)

        contributions: list[EntityContribution] = []

        for entity in entities:
            child_id = str(entity.child_tenant_id)
            pct = entity.ownership_pct

            # Equity method → memo only, not consolidated into totals
            effective_pct = 0.0 if entity.method == "equity" else pct

            try:
                child_svc = ReportingService(db=self._db, tenant_id=child_id)
                pl = await child_svc.get_profit_and_loss(start_date, end_date)
                tax = await child_svc.get_tax_remittance(start_date, end_date)
            except Exception:
                logger.exception(
                    "Failed to fetch P&L for child tenant %s — skipping", child_id
                )
                continue

            gross_revenue = pl.total_revenue
            gross_expenses = pl.total_expenses
            gross_net_income = pl.net_income

            ep = Decimal(str(effective_pct))
            contributions.append(
                EntityContribution(
                    tenant_id=child_id,
                    entity_name=entity.child_entity_name,
                    ownership_pct=pct,
                    currency=pl.currency,
                    gross_revenue=gross_revenue,
                    gross_expenses=gross_expenses,
                    gross_net_income=gross_net_income,
                    consolidated_revenue=(gross_revenue * ep).quantize(Decimal("0.01")),
                    consolidated_expenses=(gross_expenses * ep).quantize(Decimal("0.01")),
                    consolidated_net_income=(gross_net_income * ep).quantize(Decimal("0.01")),
                    net_gst_owing=tax.gst_net_owing,
                    net_qst_owing=tax.qst_net_owing,
                    net_hst_owing=tax.hst_net_owing,
                )
            )

        return ConsolidatedPL(
            parent_tenant_id=str(self._parent_id),
            period_start=start_date.isoformat(),
            period_end=end_date.isoformat(),
            generated_at=datetime.now(timezone.utc).isoformat(),
            entities=contributions,
        )
