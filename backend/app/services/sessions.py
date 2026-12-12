from datetime import timedelta

from fastapi import Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import hash_token, new_token
from app.core.time import utcnow
from app.models.user import User, UserSession


def create_session(db: Session, user: User, ip: str | None, user_agent: str | None) -> tuple[str, UserSession]:
    s = get_settings()
    token = new_token()
    now = utcnow()
    sess = UserSession(
        token_hash=hash_token(token),
        csrf_token=new_token(),
        user_id=user.id,
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(minutes=s.session_ttl_minutes),
        ip_address=ip,
        user_agent=(user_agent or "")[:300],
    )
    db.add(sess)
    return token, sess


def find_valid_session(db: Session, token: str) -> UserSession | None:
    s = get_settings()
    sess = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if sess is None:
        return None
    now = utcnow()
    if sess.expires_at <= now or sess.last_seen_at <= now - timedelta(minutes=s.session_idle_minutes):
        db.delete(sess)
        db.commit()
        return None
    # Sliding idle timeout; avoid a write on every request.
    if now - sess.last_seen_at > timedelta(minutes=1):
        sess.last_seen_at = now
        db.commit()
    return sess


def revoke_user_sessions(db: Session, user_id: int, keep: UserSession | None = None) -> None:
    stmt = delete(UserSession).where(UserSession.user_id == user_id)
    if keep is not None:
        stmt = stmt.where(UserSession.id != keep.id)
    db.execute(stmt)


def set_session_cookies(response: Response, token: str, csrf: str) -> None:
    s = get_settings()
    max_age = s.session_ttl_minutes * 60
    response.set_cookie(
        s.session_cookie_name, token, max_age=max_age, httponly=True,
        secure=s.cookie_secure, samesite="strict", path="/",
    )
    # Readable by JS: the SPA echoes it in the X-CSRF-Token header (double submit).
    response.set_cookie(
        s.csrf_cookie_name, csrf, max_age=max_age, httponly=False,
        secure=s.cookie_secure, samesite="strict", path="/",
    )


def clear_session_cookies(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.session_cookie_name, path="/", secure=s.cookie_secure, httponly=True, samesite="strict")
    response.delete_cookie(s.csrf_cookie_name, path="/", secure=s.cookie_secure, samesite="strict")
