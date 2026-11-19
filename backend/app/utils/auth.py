"""Authentication middleware and FastAPI dependencies."""

from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings as app_settings
from app.services.auth_service import AuthError, auth_service

# Bearer token scheme (auto_error=False so we can craft our own 401s)
security = HTTPBearer(auto_error=False)

_ANONYMOUS = {"user_id": "anonymous", "username": "anonymous", "role": "admin"}


def require_auth(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> dict:
    """Require valid authentication for an endpoint.

    Returns the user dict if authenticated, raises HTTPException otherwise.
    When ``AUTH_ENABLED`` is False, authentication is bypassed (development).
    """
    if not app_settings.AUTH_ENABLED:
        return dict(_ANONYMOUS)

    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        return auth_service.get_current_user(credentials.credentials)
    except AuthError as e:
        raise HTTPException(
            status_code=e.status_code,
            detail=e.message,
            headers={"WWW-Authenticate": "Bearer"},
        )


def require_admin(current_user: dict = Depends(require_auth)) -> dict:
    """Require admin role for an endpoint."""
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


def optional_auth(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> Optional[dict]:
    """Optionally authenticate — returns user dict or None."""
    if not app_settings.AUTH_ENABLED:
        return dict(_ANONYMOUS)
    if not credentials or not credentials.credentials:
        return None
    try:
        return auth_service.get_current_user(credentials.credentials)
    except AuthError:
        return None


def require_auth_for_download(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> dict:
    """Authenticate a download request via Bearer header or ``?token=`` query.

    Browser download links cannot set an Authorization header, so we also
    accept the access token as a query parameter. This keeps uploaded files
    protected while allowing working download links from the UI.
    """
    if not app_settings.AUTH_ENABLED:
        return dict(_ANONYMOUS)

    token: Optional[str] = None
    if credentials and credentials.credentials:
        token = credentials.credentials
    else:
        token = request.query_params.get("token")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        return auth_service.get_current_user(token)
    except AuthError as e:
        raise HTTPException(
            status_code=e.status_code,
            detail=e.message,
            headers={"WWW-Authenticate": "Bearer"},
        )
