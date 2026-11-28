"""Single-admin JWT + HttpOnly cookie authentication for /admin/* endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.bcrypt import BcryptHasher

from dmai_agent.api.schemas import AuthStatusResponse, LoginRequest
from dmai_agent.config import Settings

if TYPE_CHECKING:
    from dmai_agent.persistence.admin_store import AdminStore

ADMIN_COOKIE_NAME = "dmai_admin_session"


class AdminAuthService:
    """Stateless JWT + bcrypt single-admin authentication service."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._password_hasher = PasswordHash((BcryptHasher(),))

    def hash_password(self, plain_password: str) -> str:
        """Hash a plaintext password with bcrypt."""
        return self._password_hasher.hash(plain_password)

    def verify_password(self, plain_password: str, password_hash: str) -> bool:
        """Verify plaintext password against stored bcrypt hash."""
        if not password_hash:
            return False
        try:
            return self._password_hasher.verify(plain_password, password_hash)
        except (UnknownHashError, ValueError):
            return False

    async def sync_admin_user(self, admin_store: AdminStore) -> None:
        """Persist configured single-admin credentials into MongoDB 'users' collection on startup."""
        if not self._settings.admin_username.strip():
            return
        await admin_store.upsert_admin_user(
            username=self._settings.admin_username,
            password_hash=self._settings.admin_password_hash,
        )

    def create_access_token(self, username: str) -> tuple[str, datetime]:
        """Issue a signed HS256 JWT token and return (token, expires_at)."""
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=self._settings.jwt_expire_minutes)
        payload = {
            "sub": username,
            "role": "admin",
            "iat": int(now.timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        token = jwt.encode(payload, self._settings.jwt_secret, algorithm="HS256")
        return token, expires_at

    def verify_token(self, token: str) -> tuple[str, datetime]:
        """Validate HS256 JWT token and return (username, expires_at)."""
        try:
            payload = jwt.decode(
                token,
                self._settings.jwt_secret,
                algorithms=["HS256"],
                options={"require": ["sub", "role", "exp", "iat"]},
            )
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sesión inválida o expirada.",
            ) from exc

        username = payload.get("sub")
        role = payload.get("role")
        exp = payload.get("exp")
        if not isinstance(username, str) or not username or role != "admin":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sesión inválida.",
            )
        expires_at = datetime.fromtimestamp(int(exp), tz=timezone.utc)
        return username, expires_at

    async def authenticate(
        self,
        username: str,
        password: str,
        admin_store: AdminStore,
    ) -> tuple[str, str, datetime] | None:
        """Validate credentials against MongoDB 'users' (or Settings fallback) and return (token, username, expires_at)."""
        stored = await admin_store.get_admin_user(username)
        if stored is not None:
            stored_username = str(stored.get("username", ""))
            stored_hash = str(stored.get("password_hash", ""))
        else:
            stored_username = self._settings.admin_username
            stored_hash = self._settings.admin_password_hash

        if username != stored_username:
            return None
        if not self.verify_password(password, stored_hash):
            return None

        token, expires_at = self.create_access_token(stored_username)
        return token, stored_username, expires_at


def get_current_admin(request: Request) -> str:
    """FastAPI dependency enforcing valid HttpOnly JWT cookie on /admin/* routes."""
    token = request.cookies.get(ADMIN_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No autenticado.",
        )
    runtime = request.app.state.runtime
    username, expires_at = runtime.admin_auth.verify_token(token)
    request.state.admin_expires_at = expires_at
    return username


router = APIRouter(prefix="/admin/auth", tags=["admin-auth"])


@router.post("/login", response_model=AuthStatusResponse)
async def admin_login(
    payload: LoginRequest,
    request: Request,
    response: Response,
) -> AuthStatusResponse:
    """Authenticate single admin user and set HttpOnly JWT session cookie."""
    runtime = request.app.state.runtime
    result = await runtime.admin_auth.authenticate(
        username=payload.username,
        password=payload.password,
        admin_store=runtime.admin_store,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas.",
        )

    token, username, expires_at = result
    response.set_cookie(
        key=ADMIN_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=runtime.settings.cookie_secure,
        path="/",
        max_age=runtime.settings.jwt_expire_minutes * 60,
    )
    return AuthStatusResponse(
        authenticated=True,
        username=username,
        expires_at=expires_at,
    )


@router.post("/logout", response_model=AuthStatusResponse)
async def admin_logout(request: Request, response: Response) -> AuthStatusResponse:
    """Clear HttpOnly JWT session cookie."""
    runtime = request.app.state.runtime
    response.delete_cookie(
        key=ADMIN_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=runtime.settings.cookie_secure,
    )
    return AuthStatusResponse(authenticated=False, username=None, expires_at=None)


@router.get("/me", response_model=AuthStatusResponse)
async def admin_me(
    request: Request,
    username: str = Depends(get_current_admin),
) -> AuthStatusResponse:
    """Return active admin session status."""
    expires_at = getattr(request.state, "admin_expires_at", None)
    return AuthStatusResponse(
        authenticated=True,
        username=username,
        expires_at=expires_at,
    )
