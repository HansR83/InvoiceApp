"""Test setup: runs against a real PostgreSQL (TEST_DATABASE_URL).

Migrations run once per session; every test runs inside a transaction that is
rolled back afterwards, so tests are isolated and the audit-log trigger stays on."""
import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/invoiceapp_test"
)
os.environ.setdefault("SECRET_KEY", "test-secret-key-123456")
os.environ.setdefault("ENVIRONMENT", "test")
import tempfile
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="ia-uploads-")

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.ratelimit import login_limiter
from app.core.security import hash_password
from app.db import get_db, get_engine
from app.main import app
from app.models.user import Role, User

PASSWORD = "Correct-horse-42"


@pytest.fixture(scope="session", autouse=True)
def migrated():
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    command.upgrade(Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini")), "head")
    yield


@pytest.fixture
def db():
    conn = get_engine().connect()
    trans = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


@pytest.fixture
def client(db):
    login_limiter.reset()
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app, base_url="https://testserver") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def make_user(db):
    def _make(email="user@example.nl", role=Role.ADMIN, password=PASSWORD, must_change=False, active=True):
        u = User(email=email, full_name=email.split("@")[0], role=role, password_hash=hash_password(password),
                 is_active=active, must_change_password=must_change)
        db.add(u)
        db.flush()
        return u
    return _make


def login(client, email, password=PASSWORD, **extra):
    r = client.post("/api/auth/login", json={"email": email, "password": password, **extra})
    if r.status_code == 200:
        client.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    return r


@pytest.fixture
def admin_client(client, make_user):
    make_user("admin@example.nl", Role.ADMIN)
    assert login(client, "admin@example.nl").status_code == 200
    return client


@pytest.fixture
def role_client(client, make_user):
    """Log in as a fresh user with the given role."""
    def _login(role: Role):
        email = f"{role.value}@example.nl"
        make_user(email, role)
        assert login(client, email).status_code == 200
        return client
    return _login
