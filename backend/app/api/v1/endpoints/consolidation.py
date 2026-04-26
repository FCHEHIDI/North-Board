"""Consolidation API endpoints — gestion des entités et P&L consolidé."""
import logging
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.rbac import Role, require_role
from app.core.db.session import get_db
from app.core.db.tenant import get_tenant_id
from app.modules.consolidation.schemas import (
    ConsolidatedPL,
    EntityRelationshipCreate,
    EntityRelationshipResponse,
)
from app.modules.consolidation.service import ConsolidationError, ConsolidationService

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_service(
    db: AsyncSession = Depends(get_db),
    tenant_id: str = Depends(get_tenant_id),
) -> ConsolidationService:
    return ConsolidationService(db=db, parent_tenant_id=tenant_id)


# ── Entity management ─────────────────────────────────────────────────────────

@router.post(
    "/entities",
    response_model=EntityRelationshipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Enregistrer une entité filiale",
    description=(
        "Lie une entité enfant (child_tenant_id) à l'entité appelante (parent). "
        "L'entité enfant doit être un tenant NorthLedger existant. "
        "Méthodes de consolidation : full (intégration globale), "
        "proportional (intégration proportionnelle), equity (mise en équivalence — mémo)."
    ),
)
async def register_entity(
    data: EntityRelationshipCreate,
    svc: ConsolidationService = Depends(_get_service),
    _: None = Depends(require_role(Role.DAF)),
) -> EntityRelationshipResponse:
    try:
        return await svc.register_entity(data)
    except ConsolidationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/entities",
    response_model=list[EntityRelationshipResponse],
    summary="Lister les entités du groupe",
)
async def list_entities(
    svc: ConsolidationService = Depends(_get_service),
    _: None = Depends(require_role(Role.VIEWER)),
) -> list[EntityRelationshipResponse]:
    return await svc.list_entities()


@router.delete(
    "/entities/{child_tenant_id}",
    response_model=EntityRelationshipResponse,
    summary="Désactiver une entité du groupe",
)
async def deactivate_entity(
    child_tenant_id: str,
    svc: ConsolidationService = Depends(_get_service),
    _: None = Depends(require_role(Role.DAF)),
) -> EntityRelationshipResponse:
    try:
        return await svc.deactivate_entity(child_tenant_id)
    except ConsolidationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


# ── Consolidated reports ──────────────────────────────────────────────────────

@router.get(
    "/pl",
    response_model=ConsolidatedPL,
    summary="P&L consolidé multi-entités",
    description=(
        "Agrège le compte de résultats de toutes les filiales actives du groupe. "
        "Chaque contribution est pondérée par le taux de détention (ownership_pct). "
        "Les éliminations inter-compagnies ne sont pas encore appliquées."
    ),
)
async def get_consolidated_pl(
    start_date: Annotated[date, Query(description="Début de période (YYYY-MM-DD)")],
    end_date: Annotated[date, Query(description="Fin de période (YYYY-MM-DD)")],
    svc: ConsolidationService = Depends(_get_service),
    _: None = Depends(require_role(Role.DAF)),
) -> ConsolidatedPL:
    return await svc.get_consolidated_pl(start_date=start_date, end_date=end_date)
