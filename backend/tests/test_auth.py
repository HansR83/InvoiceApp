from datetime import timedelta

import pyotp
from sqlalchemy import select

from app.config import get_settings
from app.core.time import utcnow
from app.models.audit import AuditLog
from app.models.user import Role, User
from tests.conftest import PASSWORD, login


def test_login_logout(client, make_user):
    make_user("a@example.nl")
    r = login(client, "a@example.nl")
    assert r.status_code == 200
    assert r.json()["email"] == "a@example.nl"
    cookie = r.headers.get_list("set-cookie")
    session_cookie = next(c for c in cookie if c.startswith("ia_session="))
    assert "HttpOnly" in session_cookie and "Secure" in session_cookie and "SameSite=strict" in session_cookie
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_wrong_password_generic_message(client, make_user):
    make_user("a@example.nl")
    r = login(client, "a@example.nl", "wrong-password-1")
    assert r.status_code == 401
    unknown = login(client, "nobody@example.nl", "wrong-password-1")
    assert unknown.status_code == 401
    assert r.json()["detail"]["message"] == unknown.json()["detail"]["message"]


def test_email_is_case_insensitive(client, make_user):
    make_user("a@example.nl")
    assert login(client, "A@Example.NL").status_code == 200


def test_lockout_after_failed_attempts(client, make_user, db):
    user = make_user("a@example.nl")
    for _ in range(get_settings().max_failed_logins):
        assert login(client, "a@example.nl", "wrong-password-1").status_code == 401
    r = login(client, "a@example.nl")  # correct password, but locked
    assert r.status_code == 423
    assert r.json()["detail"]["code"] == "account_locked"
    # after the lock expires, login works again
    user.locked_until = utcnow() - timedelta(seconds=1)
    db.flush()
    assert login(client, "a@example.nl").status_code == 200
    failures = db.scalars(select(AuditLog).where(AuditLog.action == "login_failed")).all()
    assert len(failures) == get_settings().max_failed_logins


def test_rate_limit(client, make_user):
    make_user("a@example.nl")
    codes = [login(client, "x@example.nl", "nope-nope-123").status_code
             for _ in range(get_settings().login_rate_limit_per_minute + 1)]
    assert codes[-1] == 429


def test_inactive_user_cannot_login(client, make_user):
    make_user("a@example.nl", active=False)
    assert login(client, "a@example.nl").status_code == 401


def test_csrf_required_for_unsafe_methods(client, make_user):
    make_user("a@example.nl")
    login(client, "a@example.nl")
    token = client.headers.pop("X-CSRF-Token")
    r = client.post("/api/auth/logout")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "csrf_failed"
    client.headers["X-CSRF-Token"] = "wrong"
    assert client.post("/api/auth/logout").status_code == 403
    client.headers["X-CSRF-Token"] = token
    assert client.post("/api/auth/logout").status_code == 200


def test_forced_password_change(client, make_user):
    make_user("a@example.nl", must_change=True)
    r = login(client, "a@example.nl")
    assert r.json()["must_change_password"] is True
    blocked = client.get("/api/users")
    assert blocked.status_code == 403 and blocked.json()["detail"]["code"] == "password_change_required"
    weak = client.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": "short"})
    assert weak.status_code == 422
    same = client.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": PASSWORD})
    assert same.status_code == 422
    ok = client.post("/api/auth/change-password",
                     json={"current_password": PASSWORD, "new_password": "Another-strong-77"})
    assert ok.status_code == 200
    assert client.get("/api/users").status_code == 200


def test_initial_admin_bootstrap(db, monkeypatch):
    from app.services.bootstrap import ensure_initial_admin
    settings = get_settings()
    monkeypatch.setattr(settings, "admin_email", "Boss@Example.nl")
    monkeypatch.setattr(settings, "admin_password", "Initial-pass-123")
    user = ensure_initial_admin(db)
    assert user is not None
    assert user.email == "boss@example.nl" and user.role == Role.ADMIN and user.must_change_password
    # idempotent: second call does nothing
    assert ensure_initial_admin(db) is None


def test_totp_flow(client, make_user):
    make_user("a@example.nl")
    login(client, "a@example.nl")
    setup = client.post("/api/auth/totp/setup").json()
    totp = pyotp.TOTP(setup["secret"])
    assert client.post("/api/auth/totp/confirm", json={"code": "000000"}).status_code == 400
    assert client.post("/api/auth/totp/confirm", json={"code": totp.now()}).status_code == 200
    client.post("/api/auth/logout")
    client.cookies.clear()
    r = login(client, "a@example.nl")
    assert r.status_code == 401 and r.json()["detail"]["code"] == "totp_required"
    assert login(client, "a@example.nl", totp_code="123456").json()["detail"]["code"] == "totp_invalid"
    assert login(client, "a@example.nl", totp_code=totp.now()).status_code == 200


def test_password_reset_requires_smtp(client, make_user):
    make_user("a@example.nl")
    r = client.post("/api/auth/forgot-password", json={"email": "a@example.nl"})
    assert r.status_code == 503


def test_password_reset_flow(client, make_user, db, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.nl")
    monkeypatch.setattr(settings, "smtp_from", "noreply@example.nl")
    sent = {}

    def fake_send(to, subject, body, attachments=None):
        sent["to"], sent["body"] = to, body

    monkeypatch.setattr("app.routers.auth.send_mail", fake_send)
    user = make_user("a@example.nl")
    # unknown address gets the same answer and no mail
    assert client.post("/api/auth/forgot-password", json={"email": "x@example.nl"}).status_code == 200
    assert not sent
    assert client.post("/api/auth/forgot-password", json={"email": "a@example.nl"}).status_code == 200
    token = sent["body"].split("token=")[1].split()[0]
    assert client.post("/api/auth/reset-password", json={"token": "x" * 20, "new_password": "New-password-99"}).status_code == 400
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "New-password-99"}).status_code == 200
    # token is single use
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "New-password-98"}).status_code == 400
    assert login(client, "a@example.nl", "New-password-99").status_code == 200
    db.refresh(user)


def test_validation_messages_are_dutch(client):
    r = client.post("/api/auth/login", json={"email": "not-an-email", "password": "x"})
    assert r.status_code == 422
    assert r.json()["detail"]["fields"][0]["message"] == "Voer een geldig e-mailadres in."


def test_password_not_in_audit_log(client, make_user, db):
    make_user("a@example.nl")
    login(client, "a@example.nl")
    for row in db.scalars(select(AuditLog)).all():
        blob = f"{row.old_value}{row.new_value}{row.note}"
        assert PASSWORD not in blob and "argon2" not in blob


def test_session_idle_timeout(client, make_user, db):
    from app.models.user import UserSession
    make_user("a@example.nl")
    login(client, "a@example.nl")
    sess = db.scalars(select(UserSession)).one()
    sess.last_seen_at = utcnow() - timedelta(minutes=get_settings().session_idle_minutes + 1)
    db.flush()
    assert client.get("/api/auth/me").json()["detail"]["code"] == "session_expired"
