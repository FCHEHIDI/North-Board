"""API v1 — main router aggregating all module routers."""
from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    budget,
    consolidation,
    health,
    invoices,
    reporting,
    tax,
    treasury,
)

api_router = APIRouter()

api_router.include_router(health.router, prefix="/health", tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Auth"])
api_router.include_router(tax.router, prefix="/tax", tags=["Tax"])
api_router.include_router(invoices.router, prefix="/invoices", tags=["Invoices"])
api_router.include_router(treasury.router, prefix="/treasury", tags=["Treasury"])
api_router.include_router(budget.router, prefix="/budgets", tags=["Budgets"])
api_router.include_router(reporting.router, prefix="/reports", tags=["Reporting"])
api_router.include_router(consolidation.router, prefix="/consolidation", tags=["Consolidation"])
