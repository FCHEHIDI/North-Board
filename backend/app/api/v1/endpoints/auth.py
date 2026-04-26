"""Auth endpoints — login and token refresh."""
import logging
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel

from app.core.auth.jwt import create_access_token
from app.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter()


class TokenResponse(BaseModel):
    """OAuth2 token response.

    Attributes:
        access_token: Signed JWT access token.
        token_type: Always 'bearer'.
        expires_in: Seconds until expiry.
    """
    access_token: str
    token_type: str = "bearer"
    expires_in: int


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate and receive JWT access token",
)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
) -> TokenResponse:
    """Authenticate user and return JWT access token.

    This is a stub — full implementation requires User model and DB lookup.
    Wired for integration with the auth module in Phase 2.

    Args:
        form_data: OAuth2 password grant form (username + password).

    Returns:
        TokenResponse with signed access token.

    Raises:
        HTTPException 401: If credentials are invalid.

    Example:
        POST /api/v1/auth/login
        Content-Type: application/x-www-form-urlencoded
        username=daf@company.com&password=secret
    """
    # TODO: replace with real DB lookup + bcrypt verification
    if form_data.username == "demo@northledger.ca" and form_data.password == "demo":  # noqa: S105
        token = create_access_token(
            user_id="00000000-0000-0000-0000-000000000001",
            tenant_id="00000000-0000-0000-0000-000000000099",
            role="daf",
        )
        return TokenResponse(
            access_token=token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    logger.warning("Failed login attempt for username=%s", form_data.username)
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
