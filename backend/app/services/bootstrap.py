import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import hash_password
from app.models.user import Role, User
from app.services import audit

log = logging.getLogger(__name__)


def ensure_initial_admin(db: Session) -> User | None:
    """Create the first admin from ADMIN_EMAIL / ADMIN_PASSWORD when no users exist."""
    s = get_settings()
    if db.scalar(select(func.count()).select_from(User)):
        return None
    if not s.admin_email or not s.admin_password:
        log.warning("No users exist and ADMIN_EMAIL / ADMIN_PASSWORD are not set.")
        return None
    user = User(
        email=s.admin_email.strip().lower(),
        full_name="Beheerder",
        password_hash=hash_password(s.admin_password),
        role=Role.ADMIN,
        is_active=True,
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    audit.record(db, user_id=None, action="create", entity_type="user", entity_id=user.id,
                 new=audit.snapshot(user), note="Initiële beheerder aangemaakt bij eerste start")
    db.commit()
    log.info("Initial admin account created for %s", user.email)
    return user
