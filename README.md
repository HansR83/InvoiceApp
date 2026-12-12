# Boekhouding — self-hosted Dutch accounting app

A self-hosted bookkeeping and invoicing application for Dutch businesses (ZZP, BV, VOF),
running in Docker with PostgreSQL.

> **Disclaimer.** This application supports your bookkeeping but is **not tax advice**.
> VAT (btw) rates, rubrieken and rules must be checked against the current rules of the
> Belastingdienst. Nothing is submitted to the Belastingdienst automatically.

## Status

Built in phases.

- Phase 1 (done): project skeleton, Docker setup, database and migrations, authentication,
  user management, 2FA and the audit log.
- Phase 2 (done): company settings, VAT engine, chart of accounts (RGS-based), relations (CRM).
- Phases 3–6: items and sales invoices, purchase invoices and bookkeeping, book years and
  reports, polish and seed data.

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
| `VIES_ENABLED` | EU VAT ID check via VIES (needs outbound internet) |
| `MAX_UPLOAD_MB` | Upload size limit |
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

## Company settings

Instellingen → Bedrijf holds the company details that appear on invoices (name, address, KvK,
btw-id, IBAN/BIC, logo), the default payment term, the invoice and credit-note number formats
and the KOR switch. The page lists which legally required fields are still missing.

Number formats use `{YYYY}` or `{YY}` for the year and `{0000}` (any number of zeros = padding)
or `{N}` for the sequence, e.g. `{YYYY}-{0000}` → `2026-0001`. Numbers are assigned only when
an invoice is finalized, from a counter per year that is locked during finalization, so the
sequence has no gaps.

## VAT (btw)

VAT codes live in the `vat_rates` table with a validity period and the rubriek of the VAT
return they map to. Percentages are never hard-coded. When the law changes a rate, set an end
date on the old row and add a new row with the new start date; documents are always calculated
with the rate that was valid on their date. Seeded codes:

| Code | Meaning | Rubriek |
|------|---------|---------|
| HOOG | 21% | 1a |
| LAAG | 9% (6% until 31-12-2018) | 1b |
| NUL | 0% | 1e |
| VRIJ | Exempt, art. 11 Wet OB | none |
| VERLEGD_NL | Domestic reverse charge, text "Btw verlegd" | 1e sales, 2a purchases |
| ICP | Intra-EU supply, text "Intracommunautaire levering, btw verlegd", customer VAT ID required | 3b sales, 4b purchases |
| EXPORT | Outside the EU | 3a sales, 4a purchases |

Calculation: each line is rounded (ROUND_HALF_UP, 2 decimals) for its net amount and its VAT,
and the invoice totals are the sums per VAT code. Credit notes mirror the original exactly.
With the KOR switched on no VAT is charged. The customer type suggests the code: an EU business
with a VAT ID gets ICP, a customer outside the EU gets EXPORT, exempt items stay exempt. The
suggestion can always be overridden. OSS rules for EU private customers are not automated.

**Check all codes, rates and rubrieken against the current rules of the Belastingdienst.**

## Chart of accounts

A simplified chart of accounts for small businesses is seeded (68 accounts, 4-digit codes),
each with its RGS reference at main-group level (e.g. `BLim`, `WOmz`). Accounts with a system
role (debtors, creditors, VAT accounts, bank, revenue per VAT type, equity, result) are used by
the booking engine and cannot be deactivated. Users can add accounts and change names; code
and type are fixed.

## Relations (CRM)

Customers and suppliers with contact persons, billing and delivery addresses, tags, a manual
timeline (notes, calls, e-mails, meetings) and an open-balance summary (filled from phase 3).
Search and filters, CSV export, and CSV import (semicolon-separated, same columns as the export;
rows are matched on relation code; a file with any error imports nothing; a dry run checks the
file first). The optional VIES check stores the result and date on the relation.

AVG/GDPR: Boekhouder and Admin can export all data of one relation as JSON and anonymize a
relation. Anonymizing removes personal data but keeps the record; finalized invoices keep their
own frozen copy of the customer's name and address because of the bewaarplicht. A relation
can be deleted only while it has no invoices or bookings. Viewing a private person's record is
logged in the audit log.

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
