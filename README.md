# Boekhouding — self-hosted Dutch accounting app

A self-hosted bookkeeping and invoicing application for Dutch businesses (ZZP, BV, VOF),
running in Docker with PostgreSQL.

> **Disclaimer.** This application supports your bookkeeping but is **not tax advice**.
> VAT (btw) rates, rubrieken and rules must be checked against the current rules of the
> Belastingdienst. Nothing is submitted to the Belastingdienst automatically.

## Status

Built in phases. Phase 1 is done: project skeleton, Docker setup, database and migrations,
authentication, user management, 2FA and the audit log. Invoicing, VAT, bookkeeping and
reports follow in phases 2–6.

## Stack

| Part      | Technology |
|-----------|------------|
| API       | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 |
| Frontend  | React, TypeScript, Vite, Tailwind CSS 4, shadcn/ui-style components, TanStack Query, i18next (nl-NL default) |
| Database  | PostgreSQL 16 |
| Auth      | Server-side sessions in HttpOnly cookies, Argon2id password hashes, optional TOTP 2FA, CSRF double-submit token |
| Runtime   | docker compose: `db`, `api`, `web` (nginx + reverse proxy for `/api`), optional `backup` |

## Quick start

```bash
cp .env.example .env
# edit .env: set POSTGRES_PASSWORD, SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD (min. 12 chars, letters and digits)
docker compose up -d
```

Open http://localhost:8080 (or `WEB_PORT`). On first start the api container waits for the
database, runs all Alembic migrations and creates the first admin from `ADMIN_EMAIL` and
`ADMIN_PASSWORD`. That admin must change the password at first login. After that the
`ADMIN_*` variables are ignored; you can remove `ADMIN_PASSWORD` from `.env`.

Running on plain `http://localhost` without TLS? Set `COOKIE_SECURE=false`, otherwise the
browser will not send the session cookie. In production keep it `true` and put the app behind
an HTTPS reverse proxy (Caddy, Traefik, nginx) that forwards to `WEB_PORT`.

## Environment variables

See [.env.example](.env.example) for the full list with comments. The important ones:

| Variable | Purpose |
|----------|---------|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Database credentials |
| `SECRET_KEY` | Long random secret |
| `PUBLIC_URL` | URL users open; used in password-reset e-mails |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | First admin, created only when no users exist |
| `COOKIE_SECURE` | `true` behind HTTPS (default) |
| `CORS_ORIGINS` | Extra allowed origins; empty = same-origin only |
| `SESSION_TTL_MINUTES`, `SESSION_IDLE_MINUTES` | Absolute and idle session lifetime |
| `MAX_FAILED_LOGINS`, `LOCKOUT_MINUTES` | Temporary account lock after failed logins |
| `LOGIN_RATE_LIMIT_PER_MINUTE` | Per-IP login limit (nginx adds its own limit too) |
| `SMTP_*` | Optional. Without SMTP, "forgot password" is disabled and an admin resets passwords |
| `BACKUP_DIR`, `BACKUP_HOUR`, `BACKUP_RETENTION_DAYS` | Nightly backup settings |

## Users and roles

| Role | Can do |
|------|--------|
| Beheerder (admin) | Everything, including users, settings and closing book years |
| Boekhouder | All financial data, audit log; no user management |
| Medewerker | CRM and draft invoices; cannot finalize or close years |
| Alleen-lezen | Read only |

Roles are enforced by the API on every endpoint. Users are never deleted, only deactivated,
because they appear in the audit trail. Admins can reset a password (the user must change it
at next login), unlock a locked account and reset 2FA.

## Audit log

Every create, update, delete and finalize on financial data, plus logins, failed logins,
logouts and password changes, is written to `audit_log` with user, time, entity, old and new
value and IP address. Passwords, hashes and secrets are never stored there. A PostgreSQL
trigger rejects every `UPDATE`, `DELETE` and `TRUNCATE` on the table, so it cannot be edited,
not even by the application.

## API documentation

OpenAPI docs are at `/api/docs` and `/api/openapi.json`, for logged-in admins only.

## Backup and restore

Start the nightly backup service (a `pg_dump` in custom format at `BACKUP_HOUR`, Europe/Amsterdam):

```bash
docker compose --profile backup up -d
```

Dumps land in `BACKUP_DIR` (default `./backups`); dumps older than `BACKUP_RETENTION_DAYS` are removed.
Take a backup right now:

```bash
docker compose run --rm backup now
```

Restore into a running stack (this replaces the current data):

```bash
docker compose stop api web
docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists < backups/invoiceapp-YYYYMMDD-HHMMSS.dump
docker compose start api web
```

Also back up the `uploads` volume (uploaded documents, from phase 3/4) and keep backups for at
least 7 years (bewaarplicht).

## Upgrading

```bash
git pull
docker compose build
docker compose up -d
```

The api container runs `alembic upgrade head` on every start, so migrations apply automatically.
Make a backup first.

## Development

```bash
# API
cd backend
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/invoiceapp
alembic upgrade head
uvicorn app.main:app --reload

# Frontend (proxies /api to localhost:8000)
cd frontend
npm install
npm run dev
```

### Tests

API tests run against a real PostgreSQL database (it is wiped and migrated at the start):

```bash
cd backend
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/invoiceapp_test pytest
```

## Security notes

- Session cookie: `HttpOnly`, `Secure`, `SameSite=Strict`; only a SHA-256 hash of the token is stored.
- CSRF: double-submit token (`ia_csrf` cookie echoed in the `X-CSRF-Token` header) on every non-GET request.
- Login: per-IP rate limit in the API and in nginx, temporary lock after repeated failures, same
  error for unknown e-mail and wrong password.
- Strict security headers and a Content Security Policy from nginx. The api container is not
  published; it is reachable only through nginx.
- Passwords and secrets are never logged.
