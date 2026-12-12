from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import AuthContext, require_roles
from app.models.audit import AuditLog
from app.models.user import Role, User
from app.schemas import AuditOut, Page

router = APIRouter(prefix="/audit-log", tags=["audit"])


@router.get("", response_model=Page[AuditOut])
def list_audit(
    _: AuthContext = Depends(require_roles(Role.ADMIN, Role.BOEKHOUDER)),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    entity_type: str | None = None,
    entity_id: str | None = None,
    action: str | None = None,
    user_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
):
    """Read-only. There are deliberately no write endpoints for the audit log."""
    tz = ZoneInfo(get_settings().timezone)
    filters = []
    if entity_type:
        filters.append(AuditLog.entity_type == entity_type)
    if entity_id:
        filters.append(AuditLog.entity_id == entity_id)
    if action:
        filters.append(AuditLog.action == action)
    if user_id:
        filters.append(AuditLog.user_id == user_id)
    if date_from:
        filters.append(AuditLog.occurred_at >= datetime.combine(date_from, time.min, tz))
    if date_to:
        filters.append(AuditLog.occurred_at < datetime.combine(date_to + timedelta(days=1), time.min, tz))

    total = db.scalar(select(func.count()).select_from(AuditLog).where(*filters)) or 0
    rows = db.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(*filters)
        .order_by(AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [AuditOut.model_validate(log, from_attributes=True).model_copy(update={"user_email": email})
             for log, email in rows]
    return Page[AuditOut](items=items, total=total, page=page, page_size=page_size)
