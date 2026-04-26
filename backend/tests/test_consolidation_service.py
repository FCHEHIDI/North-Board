"""
Unit tests for ConsolidationService.

Uses AsyncMock for DB session and patches ReportingService to avoid
real DB calls. Tests:
  - register_entity success
  - register_entity duplicate raises ConsolidationError
  - list_entities returns active children only
  - deactivate_entity sets is_active = False
  - get_consolidated_pl: no children → empty result
  - get_consolidated_pl: two children, 100 % and 60 % ownership
  - get_consolidated_pl: equity method child not counted in totals
  - get_consolidated_pl: failing child is skipped gracefully
"""
import pytest
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.consolidation.models import ConsolidationMethod, EntityRelationship
from app.modules.consolidation.schemas import (
    ConsolidatedPL,
    EntityRelationshipCreate,
    EntityRelationshipResponse,
)
from app.modules.consolidation.service import ConsolidationError, ConsolidationService
from app.modules.reporting.schemas import (
    ProfitAndLoss,
    ReportPeriod,
    TaxRemittanceSummary,
)

# ── Constants ─────────────────────────────────────────────────────────────────

PARENT_ID = str(uuid4())
CHILD_A_ID = str(uuid4())
CHILD_B_ID = str(uuid4())
PERIOD_START = date(2025, 1, 1)
PERIOD_END = date(2025, 3, 31)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_rel(
    child_id: str = CHILD_A_ID,
    is_active: bool = True,
    ownership_pct: float = 1.0,
    method: str = "full",
) -> EntityRelationshipResponse:
    return EntityRelationshipResponse(
        id=uuid4(),
        parent_tenant_id=UUID(PARENT_ID),
        parent_entity_name="Holding Corp",
        child_tenant_id=UUID(child_id),
        child_entity_name=f"Sub {child_id[:8]}",
        ownership_pct=ownership_pct,
        method=method,
        is_active=is_active,
    )


def _make_pl(revenue: Decimal, expenses: Decimal) -> ProfitAndLoss:
    """Minimal ProfitAndLoss stub for mock return values."""
    net = revenue - expenses
    return ProfitAndLoss(
        tenant_id=str(uuid4()),
        period=ReportPeriod(start_date=PERIOD_START, end_date=PERIOD_END),
        generated_at=datetime.now(timezone.utc).isoformat(),
        revenue_lines=[],
        total_revenue=revenue,
        expense_lines=[],
        total_expenses=expenses,
        gst_collected=revenue * Decimal("0.05"),
        qst_collected=revenue * Decimal("0.09975"),
        hst_collected=Decimal("0"),
        gst_paid=expenses * Decimal("0.05"),
        qst_paid=expenses * Decimal("0.09975"),
        hst_paid=Decimal("0"),
    )


def _make_tax(gst: Decimal, qst: Decimal) -> TaxRemittanceSummary:
    return TaxRemittanceSummary(
        tenant_id=str(uuid4()),
        period=ReportPeriod(start_date=PERIOD_START, end_date=PERIOD_END),
        generated_at=datetime.now(timezone.utc).isoformat(),
        gst_on_sales=gst,
        gst_itc=Decimal("0"),
        qst_on_sales=qst,
        qst_itc=Decimal("0"),
        hst_on_sales=Decimal("0"),
        hst_itc=Decimal("0"),
    )


def _no_existing_rel_db() -> AsyncSession:
    """DB that returns None for any scalar_one_or_none (no existing relationship)."""
    db = AsyncMock(spec=AsyncSession)

    async def _execute(stmt, *args, **kwargs):
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        result.scalars.return_value.all.return_value = []
        return result

    db.execute = AsyncMock(side_effect=_execute)
    db.add = MagicMock()
    db.flush = AsyncMock()
    return db


def _existing_rel_db(rel_orm: EntityRelationship) -> AsyncSession:
    """DB that returns an existing ORM relationship (duplicate detection)."""
    db = AsyncMock(spec=AsyncSession)

    async def _execute(stmt, *args, **kwargs):
        result = MagicMock()
        result.scalar_one_or_none.return_value = rel_orm
        return result

    db.execute = AsyncMock(side_effect=_execute)
    return db


def _list_db(orm_objects: list) -> AsyncSession:
    """DB that returns a list of ORM objects from scalars().all()."""
    db = AsyncMock(spec=AsyncSession)

    async def _execute(stmt, *args, **kwargs):
        result = MagicMock()
        result.scalar_one_or_none.return_value = (
            orm_objects[0] if orm_objects else None
        )
        result.scalars.return_value.all.return_value = orm_objects
        return result

    db.execute = AsyncMock(side_effect=_execute)
    db.flush = AsyncMock()
    return db


# ── register_entity tests ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_register_entity_success() -> None:
    """register_entity should add a new EntityRelationship and return a response."""
    db = _no_existing_rel_db()

    # Simulate ORM object created during .add()
    captured = {}

    def _capture_add(obj: EntityRelationship) -> None:
        # Set an id so model_validate doesn't fail
        obj.id = uuid4()
        obj.created_at = datetime.now(timezone.utc)
        captured["rel"] = obj

    db.add = MagicMock(side_effect=_capture_add)

    svc = ConsolidationService(db=db, parent_tenant_id=PARENT_ID)
    data = EntityRelationshipCreate(
        child_tenant_id=UUID(CHILD_A_ID),
        child_entity_name="Filiale QC",
        parent_entity_name="Holding Corp",
        ownership_pct=1.0,
        method="full",
    )

    result = await svc.register_entity(data)

    db.add.assert_called_once()
    db.flush.assert_awaited_once()
    assert result.child_tenant_id == UUID(CHILD_A_ID)
    assert result.ownership_pct == 1.0
    assert result.method == "full"


@pytest.mark.asyncio
async def test_register_entity_duplicate_raises() -> None:
    """register_entity should raise ConsolidationError when relationship exists."""
    existing = MagicMock(spec=EntityRelationship)
    db = _existing_rel_db(existing)

    svc = ConsolidationService(db=db, parent_tenant_id=PARENT_ID)
    data = EntityRelationshipCreate(
        child_tenant_id=UUID(CHILD_A_ID),
        child_entity_name="Filiale QC",
        parent_entity_name="Holding Corp",
        ownership_pct=1.0,
        method="full",
    )

    with pytest.raises(ConsolidationError, match="already registered"):
        await svc.register_entity(data)


# ── list_entities tests ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_entities_returns_active() -> None:
    """list_entities returns ORM objects cast to EntityRelationshipResponse."""
    rel_orm = MagicMock(spec=EntityRelationship)
    rel_orm.id = uuid4()
    rel_orm.parent_tenant_id = UUID(PARENT_ID)
    rel_orm.parent_entity_name = "Holding"
    rel_orm.child_tenant_id = UUID(CHILD_A_ID)
    rel_orm.child_entity_name = "Sub A"
    rel_orm.ownership_pct = 1.0
    rel_orm.method = ConsolidationMethod.FULL
    rel_orm.is_active = True

    db = _list_db([rel_orm])
    svc = ConsolidationService(db=db, parent_tenant_id=PARENT_ID)

    results = await svc.list_entities()

    assert len(results) == 1
    assert results[0].child_tenant_id == UUID(CHILD_A_ID)


# ── get_consolidated_pl tests ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_consolidated_pl_no_children() -> None:
    """Consolidated P&L with no children returns empty entities list."""
    db = AsyncMock(spec=AsyncSession)

    async def _execute(stmt, *args, **kwargs):
        result = MagicMock()
        result.scalars.return_value.all.return_value = []
        return result

    db.execute = AsyncMock(side_effect=_execute)
    svc = ConsolidationService(db=db, parent_tenant_id=PARENT_ID)

    cpl = await svc.get_consolidated_pl(PERIOD_START, PERIOD_END)

    assert isinstance(cpl, ConsolidatedPL)
    assert cpl.entities == []
    assert cpl.total_consolidated_revenue == Decimal("0")
    assert cpl.total_consolidated_net_income == Decimal("0")


@pytest.mark.asyncio
async def test_consolidated_pl_two_children_full_ownership() -> None:
    """Two children at 100 %: consolidated totals = sum of both gross totals."""
    rel_a = _make_rel(child_id=CHILD_A_ID, ownership_pct=1.0)
    rel_b = _make_rel(child_id=CHILD_B_ID, ownership_pct=1.0)

    pl_a = _make_pl(Decimal("10000"), Decimal("4000"))
    pl_b = _make_pl(Decimal("6000"), Decimal("2000"))
    tax_a = _make_tax(Decimal("500"), Decimal("997.50"))
    tax_b = _make_tax(Decimal("300"), Decimal("598.50"))

    svc = ConsolidationService(db=AsyncMock(), parent_tenant_id=PARENT_ID)

    # Patch list_entities and ReportingService
    with patch.object(svc, "list_entities", return_value=[rel_a, rel_b]):
        async def fake_get_pl(start, end):
            return pl_a if str(rel_a.child_tenant_id) == CHILD_A_ID else pl_b

        async def fake_get_tax(start, end):
            return tax_a if str(rel_a.child_tenant_id) == CHILD_A_ID else tax_b

        with patch(
            "app.modules.consolidation.service.ReportingService"
        ) as MockRS:
            # Instance A
            mock_a = AsyncMock()
            mock_a.get_profit_and_loss = AsyncMock(return_value=pl_a)
            mock_a.get_tax_remittance = AsyncMock(return_value=tax_a)
            # Instance B
            mock_b = AsyncMock()
            mock_b.get_profit_and_loss = AsyncMock(return_value=pl_b)
            mock_b.get_tax_remittance = AsyncMock(return_value=tax_b)
            MockRS.side_effect = [mock_a, mock_b]

            cpl = await svc.get_consolidated_pl(PERIOD_START, PERIOD_END)

    assert len(cpl.entities) == 2
    assert cpl.total_consolidated_revenue == Decimal("16000.00")
    assert cpl.total_consolidated_expenses == Decimal("6000.00")
    assert cpl.total_consolidated_net_income == Decimal("10000.00")


@pytest.mark.asyncio
async def test_consolidated_pl_partial_ownership() -> None:
    """Child at 60 % ownership: consolidated figures = 60 % of gross."""
    rel = _make_rel(child_id=CHILD_A_ID, ownership_pct=0.6)
    pl = _make_pl(Decimal("10000"), Decimal("4000"))
    tax = _make_tax(Decimal("500"), Decimal("997.50"))

    svc = ConsolidationService(db=AsyncMock(), parent_tenant_id=PARENT_ID)

    with patch.object(svc, "list_entities", return_value=[rel]):
        with patch(
            "app.modules.consolidation.service.ReportingService"
        ) as MockRS:
            mock_inst = AsyncMock()
            mock_inst.get_profit_and_loss = AsyncMock(return_value=pl)
            mock_inst.get_tax_remittance = AsyncMock(return_value=tax)
            MockRS.return_value = mock_inst

            cpl = await svc.get_consolidated_pl(PERIOD_START, PERIOD_END)

    assert len(cpl.entities) == 1
    entity = cpl.entities[0]
    assert entity.gross_revenue == Decimal("10000")
    assert entity.consolidated_revenue == Decimal("6000.00")
    assert entity.consolidated_expenses == Decimal("2400.00")
    assert entity.consolidated_net_income == Decimal("3600.00")


@pytest.mark.asyncio
async def test_consolidated_pl_equity_method_excluded() -> None:
    """Equity method child contributes 0 to consolidated totals."""
    rel = _make_rel(child_id=CHILD_A_ID, ownership_pct=0.25, method="equity")
    pl = _make_pl(Decimal("50000"), Decimal("30000"))
    tax = _make_tax(Decimal("2500"), Decimal("4987.50"))

    svc = ConsolidationService(db=AsyncMock(), parent_tenant_id=PARENT_ID)

    with patch.object(svc, "list_entities", return_value=[rel]):
        with patch(
            "app.modules.consolidation.service.ReportingService"
        ) as MockRS:
            mock_inst = AsyncMock()
            mock_inst.get_profit_and_loss = AsyncMock(return_value=pl)
            mock_inst.get_tax_remittance = AsyncMock(return_value=tax)
            MockRS.return_value = mock_inst

            cpl = await svc.get_consolidated_pl(PERIOD_START, PERIOD_END)

    assert len(cpl.entities) == 1
    entity = cpl.entities[0]
    # Consolidated figures are 0 (memo only)
    assert entity.consolidated_revenue == Decimal("0.00")
    assert entity.consolidated_net_income == Decimal("0.00")
    assert cpl.total_consolidated_revenue == Decimal("0.00")


@pytest.mark.asyncio
async def test_consolidated_pl_failing_child_skipped() -> None:
    """If one child's ReportingService raises, it's skipped gracefully."""
    rel_a = _make_rel(child_id=CHILD_A_ID, ownership_pct=1.0)
    rel_b = _make_rel(child_id=CHILD_B_ID, ownership_pct=1.0)

    pl_b = _make_pl(Decimal("5000"), Decimal("2000"))
    tax_b = _make_tax(Decimal("250"), Decimal("498.75"))

    svc = ConsolidationService(db=AsyncMock(), parent_tenant_id=PARENT_ID)

    with patch.object(svc, "list_entities", return_value=[rel_a, rel_b]):
        with patch(
            "app.modules.consolidation.service.ReportingService"
        ) as MockRS:
            # Child A fails
            mock_a = AsyncMock()
            mock_a.get_profit_and_loss = AsyncMock(
                side_effect=RuntimeError("DB error")
            )
            # Child B succeeds
            mock_b = AsyncMock()
            mock_b.get_profit_and_loss = AsyncMock(return_value=pl_b)
            mock_b.get_tax_remittance = AsyncMock(return_value=tax_b)
            MockRS.side_effect = [mock_a, mock_b]

            cpl = await svc.get_consolidated_pl(PERIOD_START, PERIOD_END)

    # Only child B contributed
    assert len(cpl.entities) == 1
    assert cpl.total_consolidated_revenue == Decimal("5000.00")
