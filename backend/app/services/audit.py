"""Audit trail helpers. Rows are append-only (enforced by a DB trigger)."""
import datetime as dt
import enum
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.models.audit import AuditLog

# Never written to the audit log.
SENSITIVE_FIELDS = {"password_hash", "totp_secret", "token_hash", "csrf_token"}


def _jsonable(value: Any) -> Any:
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def snapshot(obj: Any, exclude: set[str] | None = None) -> dict[str, Any]:
    """Column values of an ORM object as a JSON-safe dict, minus secrets."""
    skip = SENSITIVE_FIELDS | (exclude or set())
    mapper = inspect(obj).mapper
    return {
        c.key: _jsonable(getattr(obj, c.key))
        for c in mapper.column_attrs
        if c.key not in skip
    }


def diff(old: dict[str, Any], new: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Reduce two snapshots to only the changed keys."""
    keys = {k for k in old.keys() | new.keys() if old.get(k) != new.get(k)}
    keys.discard("updated_at")
    return {k: old.get(k) for k in keys}, {k: new.get(k) for k in keys}


def record(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: Any = None,
    old: dict[str, Any] | None = None,
    new: dict[str, Any] | None = None,
    ip: str | None = None,
    note: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=None if entity_id is None else str(entity_id),
        old_value=old,
        new_value=new,
        ip_address=ip,
        note=note,
    )
    db.add(entry)
    return entry
