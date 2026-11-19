"""Authentication endpoints — login, token refresh, user info."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config import settings as app_settings
from app.services.auth_service import AuthError, auth_service
from app.utils.auth import require_auth

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=200)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=100)
    password: str = Field(..., min_length=8, max_length=200)


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    username: str


class AuthStatusResponse(BaseModel):
    registered: bool
    auth_enabled: bool


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=200)


class ChangePasswordResponse(BaseModel):
    success: bool
    message: str


class UserResponse(BaseModel):
    username: str
    role: str


def _issue_tokens(user: dict) -> LoginResponse:
    access_token = auth_service.create_access_token(
        data={"sub": user["user_id"], "username": user["username"], "role": user["role"]},
    )
    refresh_token = auth_service.create_refresh_token(
        data={"sub": user["user_id"], "username": user["username"]},
    )
    return LoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=app_settings.AUTH_TOKEN_EXPIRE_MINUTES * 60,
        username=user["username"],
    )


@router.get("/status", response_model=AuthStatusResponse)
async def auth_status():
    """Public: whether an admin exists and whether auth is enforced.

    The frontend uses this to show the registration screen on first run and the
    login screen afterwards.
    """
    return AuthStatusResponse(
        registered=auth_service.is_registered(),
        auth_enabled=app_settings.AUTH_ENABLED,
    )


@router.post("/register", response_model=LoginResponse, status_code=201)
async def register(data: RegisterRequest):
    """First-run admin registration. Rejected once an admin already exists."""
    try:
        user = auth_service.register_admin(data.username, data.password)
    except AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)
    return _issue_tokens(user)


@router.post("/login", response_model=LoginResponse)
async def login(data: LoginRequest):
    """Authenticate user and return JWT tokens."""
    try:
        user = auth_service.authenticate_user(data.username, data.password)
    except AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)
    return _issue_tokens(user)


@router.post("/refresh")
async def refresh_token(refresh_token: str):
    """Refresh an expired access token using a refresh token."""
    try:
        payload = auth_service.decode_token(refresh_token, "refresh")
    except AuthError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    user_id = payload.get("sub")
    username = payload.get("username")

    new_access_token = auth_service.create_access_token(
        data={"sub": user_id, "username": username, "role": "admin"},
    )

    return {"access_token": new_access_token, "token_type": "bearer"}


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(user: dict = Depends(require_auth)):
    """Get current authenticated user information."""
    return UserResponse(
        username=user.get("username") or "anonymous",
        role=user.get("role", "user"),
    )


@router.post("/change-password", response_model=ChangePasswordResponse)
async def change_password(
    data: ChangePasswordRequest,
    user: dict = Depends(require_auth),
):
    """Change the admin password.

    Verifies the current password against the active hash and persists the new
    hash to the runtime state file (so the change survives without editing
    .env). All previously issued tokens remain valid until expiry.
    """
    current_hash = auth_service.get_admin_password_hash()
    if not current_hash or not auth_service.verify_password(
        data.current_password, current_hash
    ):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    auth_service.set_admin_password(data.new_password)
    return ChangePasswordResponse(
        success=True,
        message="Password changed successfully.",
    )
