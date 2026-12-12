from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.core.security import hash_password, password_problems
from app.db import get_db
from app.deps import AuthContext, require_admin
from app.models.user import Role, User
from app.schemas import AdminResetIn, MessageOut, UserCreateIn, UserOut, UserUpdateIn
from app.services import audit
from app.services.sessions import revoke_user_sessions

router = APIRouter(prefix="/users", tags=["users"])


def _policy(password: str) -> None:
    problems = password_problems(password)
    if problems:
        raise AppError(422, "weak_password", " ".join(problems))


def _email_taken(db: Session, email: str, exclude_id: int | None = None) -> bool:
    stmt = select(User.id).where(User.email == email)
    if exclude_id:
        stmt = stmt.where(User.id != exclude_id)
    return db.scalar(stmt) is not None


def _active_admins(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User).where(User.role == Role.ADMIN, User.is_active.is_(True))) or 0


@router.get("", response_model=list[UserOut])
def list_users(_: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.is_active.desc(), User.email)).all()


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, _: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise not_found("Gebruiker")
    return user


@router.post("", response_model=UserOut, status_code=201)
def create_user(data: UserCreateIn, ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    if _email_taken(db, email):
        raise AppError(409, "email_taken", "Er bestaat al een gebruiker met dit e-mailadres.")
    _policy(data.password)
    user = User(email=email, full_name=data.full_name.strip(), role=data.role,
                password_hash=hash_password(data.password), is_active=True, must_change_password=True)
    db.add(user)
    db.flush()
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="user", entity_id=user.id,
                 new=audit.snapshot(user), ip=ctx.ip)
    db.commit()
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdateIn, ctx: AuthContext = Depends(require_admin),
                db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise not_found("Gebruiker")
    before = audit.snapshot(user)
    changes = data.model_dump(exclude_unset=True)
    if "email" in changes and changes["email"] is not None:
        changes["email"] = changes["email"].strip().lower()
        if _email_taken(db, changes["email"], exclude_id=user.id):
            raise AppError(409, "email_taken", "Er bestaat al een gebruiker met dit e-mailadres.")
    losing_admin = user.role == Role.ADMIN and user.is_active and (
        changes.get("role", Role.ADMIN) != Role.ADMIN or changes.get("is_active") is False
    )
    if losing_admin and _active_admins(db) <= 1:
        raise AppError(409, "last_admin", "De laatste actieve beheerder kan niet worden gedeactiveerd of gedegradeerd.")
    if user.id == ctx.user.id and changes.get("is_active") is False:
        raise AppError(409, "self_deactivate", "U kunt uw eigen account niet deactiveren.")
    for key, value in changes.items():
        if value is not None:
            setattr(user, key, value)
    if changes.get("is_active") is False:
        revoke_user_sessions(db, user.id)
    db.flush()
    old, new = audit.diff(before, audit.snapshot(user))
    if new:
        action = "deactivate" if changes.get("is_active") is False else "update"
        audit.record(db, user_id=ctx.user.id, action=action, entity_type="user", entity_id=user.id,
                     old=old, new=new, ip=ctx.ip)
    db.commit()
    return user


@router.post("/{user_id}/reset", response_model=MessageOut)
def admin_reset(user_id: int, data: AdminResetIn, ctx: AuthContext = Depends(require_admin),
                db: Session = Depends(get_db)):
    """Set a temporary password, unlock the account and force a change on next login."""
    user = db.get(User, user_id)
    if not user:
        raise not_found("Gebruiker")
    _policy(data.new_password)
    user.password_hash = hash_password(data.new_password)
    user.must_change_password = True
    user.failed_login_count = 0
    user.locked_until = None
    if data.reset_totp:
        user.totp_enabled = False
        user.totp_secret = None
    revoke_user_sessions(db, user.id)
    audit.record(db, user_id=ctx.user.id, action="password_reset_by_admin", entity_type="user", entity_id=user.id,
                 ip=ctx.ip, note="2FA ook gereset" if data.reset_totp else None)
    db.commit()
    return MessageOut(message="Wachtwoord gereset. De gebruiker moet het bij de volgende login wijzigen.")


@router.post("/{user_id}/unlock", response_model=UserOut)
def unlock_user(user_id: int, ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise not_found("Gebruiker")
    user.locked_until = None
    user.failed_login_count = 0
    audit.record(db, user_id=ctx.user.id, action="unlock", entity_type="user", entity_id=user.id, ip=ctx.ip)
    db.commit()
    return user
