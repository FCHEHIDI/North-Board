"""Multi-tenant middleware — extracts and validates X-Tenant-ID header.

Every request must carry X-Tenant-ID. The middleware resolves the tenant
and sets it in request.state so all downstream handlers can use it without
repeating tenant lookups.
"""
import logging
import uuid
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)

# Paths that do not require a tenant context
_PUBLIC_PATHS = {"/api/v1/auth/login", "/api/v1/auth/refresh", "/api/docs", "/api/redoc", "/health"}


class TenantMiddleware(BaseHTTPMiddleware):
    """Resolve tenant from X-Tenant-ID header and attach to request state."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request — resolve tenant context.

        Args:
            request: Incoming HTTP request.
            call_next: Next middleware or route handler.

        Returns:
            HTTP response.
        """
        if request.url.path in _PUBLIC_PATHS:
            return await call_next(request)

        tenant_id = request.headers.get("X-Tenant-ID")
        if not tenant_id:
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=400,
                content={"detail": "Missing X-Tenant-ID header"},
            )

        try:
            uuid.UUID(tenant_id)
        except ValueError:
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=400,
                content={"detail": "Invalid X-Tenant-ID format — must be UUID"},
            )

        request.state.tenant_id = tenant_id
        logger.debug("Tenant resolved: %s path=%s", tenant_id, request.url.path)
        return await call_next(request)


async def get_tenant_id(request: Request) -> str:
    """FastAPI dependency — returns current tenant ID from request state.

    Args:
        request: Incoming HTTP request (injected by FastAPI).

    Returns:
        Tenant UUID as string.

    Raises:
        HTTPException: 400 if tenant context is missing (should not happen
            when TenantMiddleware is active, but guards against direct usage).
    """
    tenant_id = getattr(request.state, "tenant_id", None)
    if not tenant_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="Missing tenant context")
    return tenant_id
