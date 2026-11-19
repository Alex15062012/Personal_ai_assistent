"""Authentication service — JWT tokens and password management."""

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import settings as app_settings

logger = logging.getLogger(__name__)

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class AuthError(Exception):
    """Authentication error."""

    def __init__(self, message: str, status_code: int = 401):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class AuthService:
    """Handle authentication operations."""

    def __init__(self):
        self.secret_key = app_settings.AUTH_SECRET_KEY
        self.token_expire_minutes = app_settings.AUTH_TOKEN_EXPIRE_MINUTES
        self.admin_username = app_settings.AUTH_ADMIN_USERNAME
        self._state_file = Path(app_settings.AUTH_STATE_FILE)

    # --- Runtime auth state (file) > env --- #

    def _read_state(self) -> dict:
        try:
            if self._state_file.is_file():
                return json.loads(self._state_file.read_text(encoding="utf-8"))
        except Exception as e:  # pragma: no cover - defensive
            logger.warning(f"Failed to read auth state file: {e}")
        return {}

    def _write_state(self, **updates) -> None:
        state = self._read_state()
        state.update(updates)
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        self._state_file.write_text(json.dumps(state), encoding="utf-8")

    def get_admin_password_hash(self) -> str:
        """Return the active admin password hash.

        A runtime override written by ``set_admin_password``/``register_admin``
        takes precedence over the ``AUTH_ADMIN_PASSWORD_HASH`` env value.
        """
        stored = self._read_state().get("admin_password_hash")
        return stored or app_settings.AUTH_ADMIN_PASSWORD_HASH

    def get_admin_username(self) -> str:
        """Active admin username (runtime override > configured default)."""
        return self._read_state().get("admin_username") or self.admin_username

    def is_registered(self) -> bool:
        """Whether an admin password has been configured (env or runtime)."""
        return bool(self.get_admin_password_hash())

    def register_admin(self, username: str, password: str) -> dict:
        """First-run admin registration. Fails if an admin already exists."""
        if self.is_registered():
            raise AuthError("Администратор уже зарегистрирован", 409)
        self._write_state(
            admin_username=username,
            admin_password_hash=self.hash_password(password),
        )
        logger.info("Admin registered (runtime state file).")
        return {"username": username, "user_id": 1, "role": "admin"}

    def set_admin_password(self, new_password: str) -> None:
        """Persist a new admin password hash to the runtime state file."""
        self._write_state(admin_password_hash=self.hash_password(new_password))
        logger.info("Admin password updated (runtime state file).")

    def hash_password(self, password: str) -> str:
        """Hash a password using bcrypt."""
        return pwd_context.hash(password)

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify a password against its hash."""
        return pwd_context.verify(plain_password, hashed_password)

    def create_access_token(
        self,
        data: dict,
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        """Create a JWT access token."""
        to_encode = data.copy()
        # RFC 7519: `sub` must be a string. python-jose rejects non-string subs.
        if "sub" in to_encode and to_encode["sub"] is not None:
            to_encode["sub"] = str(to_encode["sub"])

        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(minutes=self.token_expire_minutes)

        to_encode.update({"exp": expire, "type": "access"})

        encoded = jwt.encode(
            to_encode,
            self.secret_key,
            algorithm="HS256",
        )
        return encoded

    def create_refresh_token(self, data: dict) -> str:
        """Create a JWT refresh token (longer lived)."""
        to_encode = data.copy()
        if "sub" in to_encode and to_encode["sub"] is not None:
            to_encode["sub"] = str(to_encode["sub"])
        expire = datetime.now(timezone.utc) + timedelta(days=30)
        to_encode.update({"exp": expire, "type": "refresh"})

        return jwt.encode(to_encode, self.secret_key, algorithm="HS256")

    def decode_token(self, token: str, expected_type: str = "access") -> dict:
        """Decode and validate a JWT token."""
        try:
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=["HS256"],
            )

            if payload.get("type") != expected_type:
                raise AuthError(f"Invalid token type: {payload.get('type')}", 401)

            return payload

        except JWTError as e:
            logger.warning(f"JWT decode error: {e}")
            raise AuthError("Invalid or expired token", 401)

    def authenticate_user(self, username: str, password: str) -> dict:
        """
        Authenticate a user with username and password.

        Single admin user with configurable credentials (env hash or runtime
        override). Verification is constant-time via bcrypt.
        """
        admin_password_hash = self.get_admin_password_hash()

        if not admin_password_hash:
            raise AuthError(
                "Администратор не зарегистрирован. Выполните регистрацию.",
                409,
            )

        if username != self.get_admin_username():
            raise AuthError("Неверный логин или пароль", 401)

        if not self.verify_password(password, admin_password_hash):
            raise AuthError("Неверный логин или пароль", 401)

        return {
            "username": username,
            "user_id": 1,
            "role": "admin",
        }

    def get_current_user(self, token: str) -> dict:
        """Extract user info from JWT token."""
        payload = self.decode_token(token, "access")
        return {
            "user_id": payload.get("sub"),
            "username": payload.get("username"),
            "role": payload.get("role", "user"),
        }


# Singleton instance
auth_service = AuthService()
