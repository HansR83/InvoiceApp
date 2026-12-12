"""Request dependencies: authentication, CSRF and role checks.

Role checks are always enforced here, in the backend, on every endpoint."""
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.errors import AppError, forbidden
from app.core.security import constant_time_equals
from app.db import get_db
from app.models.user import Role, User, UserSession
from app.services.sessions import find_valid_session

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass
class AuthContext:
    user: User
    session: UserSession
    ip: str | None


def client_ip(request: Request) -> str | None:
    # nginx sets X-Real-IP; uvicorn runs with --proxy-headers for X-Forwarded-For.
    return request.headers.get("x-real-ip") or (request.client.host if request.client else None)


def _authenticate(request: Request, db: Session) -> AuthContext:
    s = get_settings()
    token = request.cookies.get(s.session_cookie_name)
    if not token:
        raise AppError(401, "not_authenticated", "U bent niet ingelogd.")
    sess = find_valid_session(db, token)
    if sess is None:
        raise AppError(401, "session_expired", "Uw sessie is verlopen. Log opnieuw in.")
    user = sess.user
    if not user.is_active:
        raise AppError(401, "not_authenticated", "Dit account is gedeactiveerd.")
    if request.method not in SAFE_METHODS:
        header = request.headers.get("x-csrf-token", "")
        if not header or not constant_time_equals(header, sess.csrf_token):
            raise AppError(403, "csrf_failed", "Beveiligingscontrole mislukt (CSRF). Vernieuw de pagina.")
    return AuthContext(user=user, session=sess, ip=client_ip(request))


def auth_allow_password_change(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    """Authenticated, even when the user still has to change their password."""
    return _authenticate(request, db)


def get_auth(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    ctx = _authenticate(request, db)
    if ctx.user.must_change_password:
        raise AppError(403, "password_change_required", "U moet eerst uw wachtwoord wijzigen.")
    return ctx


def require_roles(*roles: Role) -> Callable[..., AuthContext]:
    allowed = set(roles)

    def checker(ctx: AuthContext = Depends(get_auth)) -> AuthContext:
        if ctx.user.role not in allowed:
            raise forbidden()
        return ctx

    return checker


# Convenience groups used across routers
ALL_ROLES = (Role.ADMIN, Role.BOEKHOUDER, Role.MEDEWERKER, Role.ALLEEN_LEZEN)
FINANCE_WRITE = (Role.ADMIN, Role.BOEKHOUDER)
require_admin = require_roles(Role.ADMIN)
require_any = require_roles(*ALL_ROLES)
