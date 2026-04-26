"""RBAC — roles and permission scopes for NorthLedger.

Roles hierarchy (highest → lowest privilege):
  super_admin > admin > daf > accountant > auditor > viewer
"""
from enum import StrEnum
from typing import Callable

from fastapi import Depends, HTTPException, Request, status

from app.core.auth.jwt import TokenPayload, decode_access_token


class Role(StrEnum):
    """User roles within a tenant."""

    SUPER_ADMIN = "super_admin"   # NorthLedger platform admin
    ADMIN = "admin"               # Tenant administrator
    DAF = "daf"                   # Directeur Administratif et Financier
    ACCOUNTANT = "accountant"     # Comptable
    AUDITOR = "auditor"           # Read-only + audit trail access
    VIEWER = "viewer"             # Read-only dashboards


# Role hierarchy — higher index = more privilege
_ROLE_LEVEL: dict[Role, int] = {
    Role.VIEWER: 0,
    Role.AUDITOR: 1,
    Role.ACCOUNTANT: 2,
    Role.DAF: 3,
    Role.ADMIN: 4,
    Role.SUPER_ADMIN: 5,
}


def get_current_user(request: Request) -> TokenPayload:
    """FastAPI dependency — extract and validate JWT from Authorization header.

    Args:
        request: Incoming HTTP request.

    Returns:
        Validated token payload with user identity.

    Raises:
        HTTPException 401: If token is missing or invalid.
    """
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = auth_header.removeprefix("Bearer ").strip()
    try:
        return decode_access_token(token)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def require_role(minimum_role: Role) -> Callable[[TokenPayload], TokenPayload]:
    """FastAPI dependency factory — enforce a minimum role level.

    Args:
        minimum_role: The minimum role required to access the endpoint.

    Returns:
        Dependency function that validates the user's role.

    Example:
        @router.delete("/invoices/{id}", dependencies=[Depends(require_role(Role.DAF))])
    """
    def _check(user: TokenPayload = Depends(get_current_user)) -> TokenPayload:
        user_level = _ROLE_LEVEL.get(Role(user.role), -1)
        required_level = _ROLE_LEVEL[minimum_role]
        if user_level < required_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient role. Required: {minimum_role}, got: {user.role}",
            )
        return user
    return _check
