"""JWT RS256 authentication — creation and validation of access/refresh tokens."""
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from jose import JWTError, jwt
from pydantic import BaseModel

from app.core.config import settings

logger = logging.getLogger(__name__)


class TokenPayload(BaseModel):
    """Validated JWT payload.

    Attributes:
        sub: Subject (user UUID).
        tenant_id: Tenant UUID.
        role: User role within the tenant.
        exp: Expiry timestamp.
        iat: Issued-at timestamp.
        jti: JWT ID (for refresh token revocation).
    """

    sub: str
    tenant_id: str
    role: str
    exp: int
    iat: int
    jti: str | None = None


def _load_key(path: str) -> str:
    """Load a PEM key from disk.

    Args:
        path: Relative path to the PEM file.

    Returns:
        PEM key string.

    Raises:
        FileNotFoundError: If the key file does not exist.
    """
    key_path = Path(path)
    if not key_path.exists():
        raise FileNotFoundError(
            f"Key file not found: {path}. "
            "Run `make generate-keys` to create RS256 key pair."
        )
    return key_path.read_text()


def create_access_token(
    user_id: str,
    tenant_id: str,
    role: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed RS256 JWT access token.

    Args:
        user_id: UUID of the authenticated user.
        tenant_id: UUID of the user's tenant.
        role: User role (daf, accountant, auditor, admin).
        expires_delta: Optional custom expiry. Defaults to settings value.

    Returns:
        Signed JWT string.
    """
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))

    payload: dict[str, Any] = {
        "sub": user_id,
        "tenant_id": tenant_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "type": "access",
    }

    private_key = _load_key(settings.JWT_PRIVATE_KEY_PATH)
    return jwt.encode(payload, private_key, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> TokenPayload:
    """Decode and validate a JWT access token.

    Args:
        token: Raw JWT string from Authorization header.

    Returns:
        Validated TokenPayload.

    Raises:
        JWTError: If the token is invalid, expired, or tampered.
    """
    public_key = _load_key(settings.JWT_PUBLIC_KEY_PATH)
    try:
        raw = jwt.decode(
            token,
            public_key,
            algorithms=[settings.JWT_ALGORITHM],  # Explicit algorithm — prevents confusion attacks
        )
    except JWTError as exc:
        logger.warning("JWT decode failed: %s", exc)
        raise

    return TokenPayload(**raw)
