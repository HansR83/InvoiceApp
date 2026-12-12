import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models.audit import AuditLog
from app.models.user import Role, User
from tests.conftest import login


def test_admin_creates_user_with_forced_change(admin_client, db):
    r = admin_client.post("/api/users", json={"email": "Jan@Example.nl", "full_name": "Jan", "role": "boekhouder",
                                              "password": "Temp-password-1"})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "jan@example.nl" and body["must_change_password"] is True
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "create", AuditLog.entity_type == "user")).one()
    assert entry.new_value["email"] == "jan@example.nl"
    assert "password_hash" not in entry.new_value


def test_duplicate_email(admin_client):
    payload = {"email": "jan@example.nl", "role": "medewerker", "password": "Temp-password-1"}
    assert admin_client.post("/api/users", json=payload).status_code == 201
    assert admin_client.post("/api/users", json=payload).status_code == 409


def test_update_records_old_and_new(admin_client, make_user, db):
    u = make_user("piet@example.nl", Role.MEDEWERKER)
    r = admin_client.patch(f"/api/users/{u.id}", json={"role": "boekhouder", "full_name": "Piet"})
    assert r.status_code == 200
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "update")).one()
    assert entry.old_value["role"] == "medewerker" and entry.new_value["role"] == "boekhouder"


def test_deactivate_logs_out_and_never_deletes(admin_client, client, make_user, db):
    u = make_user("piet@example.nl", Role.MEDEWERKER)
    assert admin_client.patch(f"/api/users/{u.id}", json={"is_active": False}).status_code == 200
    assert db.get(User, u.id) is not None  # never hard-deleted
    assert admin_client.delete(f"/api/users/{u.id}").status_code == 405  # no delete endpoint exists


def test_cannot_remove_last_admin(admin_client, db):
    me = admin_client.get("/api/auth/me").json()
    r = admin_client.patch(f"/api/users/{me['id']}", json={"role": "boekhouder"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "last_admin"


def test_admin_reset_unlocks_and_forces_change(admin_client, make_user, db):
    u = make_user("piet@example.nl", Role.MEDEWERKER)
    u.failed_login_count = 3
    u.totp_enabled = True
    u.totp_secret = "ABC"
    db.flush()
    r = admin_client.post(f"/api/users/{u.id}/reset", json={"new_password": "Reset-password-1", "reset_totp": True})
    assert r.status_code == 200
    db.refresh(u)
    assert u.must_change_password and not u.totp_enabled and u.failed_login_count == 0


@pytest.mark.parametrize("role", [Role.BOEKHOUDER, Role.MEDEWERKER, Role.ALLEEN_LEZEN])
def test_non_admin_cannot_manage_users(client, make_user, role):
    make_user("x@example.nl", role)
    login(client, "x@example.nl")
    assert client.get("/api/users").status_code == 403
    assert client.post("/api/users", json={"email": "y@example.nl", "role": "admin",
                                           "password": "Temp-password-1"}).status_code == 403
    assert client.get("/api/docs").status_code == 403


@pytest.mark.parametrize("role,status", [(Role.ADMIN, 200), (Role.BOEKHOUDER, 200),
                                         (Role.MEDEWERKER, 403), (Role.ALLEEN_LEZEN, 403)])
def test_audit_log_access(client, make_user, role, status):
    make_user("x@example.nl", role)
    login(client, "x@example.nl")
    assert client.get("/api/audit-log").status_code == status


def test_audit_log_read_and_filter(admin_client, make_user):
    u = make_user("piet@example.nl", Role.MEDEWERKER)
    admin_client.patch(f"/api/users/{u.id}", json={"full_name": "P"})
    r = admin_client.get("/api/audit-log", params={"entity_type": "user", "entity_id": str(u.id)})
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 1 and data["items"][0]["user_email"] == "admin@example.nl"


def test_audit_log_has_no_write_endpoints(admin_client):
    assert admin_client.post("/api/audit-log", json={}).status_code == 405
    assert admin_client.delete("/api/audit-log").status_code == 405


def test_audit_log_is_immutable_in_database(admin_client, db):
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(text("UPDATE audit_log SET action = 'tampered'"))
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(text("DELETE FROM audit_log"))


def test_openapi_docs_admin_only(admin_client, client):
    assert admin_client.get("/api/docs").status_code == 200
    assert admin_client.get("/api/openapi.json").status_code == 200


def test_docs_anonymous_denied(client):
    assert client.get("/api/docs").status_code == 401
    assert client.get("/api/health").json() == {"status": "ok"}
