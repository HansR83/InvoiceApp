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
- Phase 3 (done): items and stock, sales invoices, invoice templates and PDF, payments,
  credit invoices, reminders.
- Phase 4 (done): purchase invoices with the original attached, journal engine, memorial entries,
  balance sheet with transactions, ledger reports, balance PDF, dashboard with charts.
- Phase 5 (done): book years with closing and reopening, period locks, VAT periods, VAT return
  in the layout of the Belastingdienst form, ICP overview, comparative figures, annual fiscal
  summary, CSV and PDF exports of all reports.
- Phase 6: polish and seed data.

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
timeline (notes, calls, e-mails, meetings) and an open-balance summary from the sales invoices.
Search and filters, CSV export, and CSV import (semicolon-separated, same columns as the export;
rows are matched on relation code; a file with any error imports nothing; a dry run checks the
file first). The optional VIES check stores the result and date on the relation.

AVG/GDPR: Boekhouder and Admin can export all data of one relation as JSON and anonymize a
relation. Anonymizing removes personal data but keeps the record; finalized invoices keep their
own frozen copy of the customer's name and address because of the bewaarplicht. A relation
can be deleted only while it has no invoices or bookings. Viewing a private person's record is
logged in the audit log.

## Items (artikelen)

Item code, name, description, unit, sales and purchase price (excl. VAT), default VAT code and
an optional revenue account. Stock tracking is optional per item: finalizing an invoice takes
stock out, finalizing a credit invoice puts it back, and Admin or Boekhouder can make manual
corrections with a reason. Every movement is kept; items with stock at or below their warning
level are marked "Lage voorraad". Items are never deleted (invoices refer to them); deactivate
an item to hide it from searches.

## Sales invoices (verkoopfacturen)

Status flow: Concept → Definitief → Verzonden → Deels betaald → Betaald, or Gecrediteerd.

- **Concept**: freely editable and deletable; it has no number yet. The editor searches
  customers and items as you type, suggests the VAT code from the customer type (EU business
  with VAT ID → ICP, outside the EU → export) and shows live totals calculated by the same
  engine that books the invoice.
- **Definitief maken** assigns the next gap-free number (format in Settings → Company) and
  is blocked, with a list of what is missing, until every art. 35a Wet OB field is present
  (company details, KvK, your VAT ID, customer name and address, descriptions, a valid VAT
  rate on the supply date, the legal VAT text). By choice of the owner, the customer's VAT
  number is not printed on invoices and is not required, also not for ICP or reverse charge.
  Note that the Belastingdienst normally expects it on those invoices.
  The exact PDF is rendered once and stored; downloading it later always returns that file.
- **Finalized invoices are immutable** and cannot be deleted. The database itself refuses
  changes to amounts, lines and stored PDFs (triggers), not only the application.
  Corrections go through a credit invoice ("Crediteren"), which starts as a concept with all
  lines negated; edit it for a partial credit. It has its own number series and refers to the
  original. A credit can never exceed what is still uncredited.
- **Due date** = invoice date + payment term (customer term, else the company default).
  Overdue invoices appear on the dashboard.
- **Payments** are registered by hand; partial payments are allowed. A wrong payment is
  corrected with a reversal ("Tegenboeken"), never by deleting it. If a credited invoice was
  already paid, the page shows the amount to refund; a refund is a negative payment.
- **Reminders**: first reminder, second reminder and aanmaning, each a PDF letter in the
  invoice's template style, optionally e-mailed. The texts are editable in Settings →
  Sjablonen → Herinneringsbrieven. For consumers, the template can include the statutory
  14-day notice with the WIK collection costs, which the app calculates.
- **E-mail** sends the stored PDF when SMTP is configured; otherwise download the PDF and
  send it yourself, then click "Markeer als verzonden".

Not built (nice-to-haves from the spec, can be added later): recurring invoices and bank
statement import.

## Invoice language

Each customer has an invoice language: Nederlands, English or Deutsch (Relations → edit;
new relations get a default from their country). Invoices and credit invoices print all
labels, the payment request, the legal VAT notes and country names in that language. Amounts
and dates keep the Dutch notation. The language is frozen in the invoice at finalization.
Reminder letters use the editable texts from Settings → Sjablonen and stay as written.

## Invoice templates

Settings → Sjablonen. Several templates with one default; each invoice can pick one. Options:
logo on/off, main colour, font (Helvetica, Serif, DejaVu Sans), header and footer text, and
which columns and blocks to print (item code, unit, discount, customer reference, supply date,
terms and conditions). The live preview is the actual PDF of a sample invoice (in any of the
three languages), drawn in the page with pdf.js, so it matches what the customer receives
exactly and works in every browser, also on phones. Invoices, credit invoices and reminder letters all use the
same template. Paper size is A4.

## Purchase invoices (inkoopfacturen)

Menu **Inkoopfacturen**. Only the Beheerder and the Boekhouder can enter and book them; the other
roles can look.

- Enter the supplier, the supplier's invoice number, the dates and one or more lines (amount
  excl. VAT, VAT code, cost account). The same supplier invoice number can only be entered once
  per supplier.
- Attach the original (PDF, PNG, JPG or WebP). It is shown next to the form while you type, and
  next to the booked invoice. Once an invoice is booked its original can no longer be replaced
  (bewaarplicht); if it had none, it can still be attached once.
- If the supplier's VAT amount differs by a few cents because of rounding, type it in
  "Btw volgens factuur". A larger difference blocks booking, because it usually means a wrong code.
- Reverse charge: choose the reverse-charge VAT code (verlegd NL, ICP for EU suppliers, or import)
  and the rate it is self-assessed at. The VAT is booked both as payable and as deductible.
- With the KOR switched on, input VAT is not deductible and is booked as part of the cost.
- A supplier credit note is entered with negative amounts.
- A line can be linked to an item with a quantity; booking adds that quantity to the stock.
- **Boeken** makes the invoice final: it gets a journal entry and can no longer be changed or
  deleted. Statuses: Concept, Open, Deels betaald, Betaald. Payments and reversals work as for
  sales invoices; a negative payment is a refund from the supplier.

## Bookkeeping (journaal, balans, rapportages)

Every finalized sales invoice, booked purchase invoice and payment creates a balanced journal
entry automatically. Existing invoices from phase 3 are booked once on the first start after the
upgrade. Journal entries can never be changed or deleted, which the database itself enforces, and
it also refuses any entry where debit and credit are not equal.

- **Journaalposten**: all entries per journal (Verkoop, Inkoop, Bank, Kas, Memoriaal). The
  Beheerder and the Boekhouder can add memorial entries (for corrections, depreciation, private
  withdrawals and deposits) and reverse them with a counter-entry.
- **Balans**: the balance sheet on any date, optionally next to the same date a year earlier (or the
  previous year end, when you pick a book year's last day). Click an account to see its transactions
  (ledger card) next to it. The button **PDF voor de aangifte inkomstenbelasting** makes the annual
  fiscal summary of a book year (see below).
- **Rapportages**: profit and loss account compared with the same period a year earlier, trial
  balance, open items per debtor and creditor by age, and the **Jaaroverzicht**. Every report has
  CSV and PDF buttons.
- **Dashboard**: revenue, costs and result for the year, bank and cash, receivables, payables and
  the VAT balance, a monthly chart of revenue against costs (also as a table), and the unpaid sales
  and purchase invoices.

## Book years (boekjaren)

Menu **Boekjaren**. A book year has a start and an end date; a broken (shorter or longer) first
year of up to two years is allowed. On the first start the app creates calendar years from your
first booking up to today, and when you book after the last year, the next year is opened
automatically. A booking before the first book year is refused: add an earlier year first.

- **Opening balance.** The ledger is continuous: the opening balance of a year is the closing
  balance sheet of the previous year, computed, not posted as a separate entry. The book year page
  shows it.
- **Closing** (Beheerder only). A checklist must be all green: the previous year is closed, there
  are no concept sales or purchase invoices in the year, every VAT period of the year is marked as
  filed, and the trial balance is in balance. Closing posts a closing entry (journal Afsluiting)
  on the last day that moves the result of the year and the private withdrawals and deposits to
  0500 Eigen vermogen, and locks the year: the database refuses every entry dated in it.
- **Reopening** (Beheerder only) needs a reason, which goes into the audit log. The closing entry is
  reversed. A year can only be reopened when the next year is still open.

## VAT periods and the VAT return (btw-aangifte)

Each book year has VAT periods (month, quarter or year; quarter by default). The Beheerder can
change the frequency from a date on.

Menu **Btw-aangifte** shows the return for a period, or any date range, in the layout of the
Belastingdienst form: rubrieken 1a–1e, 2a, 3a–3c, 4a, 4b and 5a–5c with the total to pay or to
reclaim. The boxes show whole euros rounded in your favour (turnover and VAT due down, input VAT
up) with the exact amount below. Click a rubriek to see the invoices and entries behind it. The
page warns when the return does not match the VAT accounts in the ledger, lists exempt turnover
that is not in the return, and leaves out invoices under the KOR. Nothing is submitted: copy the
amounts into Mijn Belastingdienst Zakelijk. The code keeps the calculation (`services/vat_return.py`)
separate from the screens so an SBR/Digipoort submission can be added later.

**Aangifte gedaan** (Beheerder or Boekhouder, after the period has ended) moves the VAT of the
period to 1450 Afdracht omzetbelasting with a memorial entry and locks the period for bookings with
VAT (sales and purchase invoices and entries on VAT accounts). Payments can still be booked. Only
the Beheerder can reopen a filed period, with a reason, for example to file a correction
(suppletie); the transfer is then reversed.

The tab **ICP-opgaaf** totals the intra-EU supplies (rubriek 3b) per customer VAT number for the
period. It does not split goods and services: do that yourself when the declaration asks for it.

## Annual fiscal summary (jaaroverzicht)

**Rapportages → Jaaroverzicht** and its PDF give, per book year: the balance sheet at year end and
the profit and loss account, both with the previous year's figures, a cost specification, the VAT
per period, and the debtors and creditors at year end. It is an attachment for you or your tax
adviser for the income tax return, not an audited annual report; fiscal corrections are not in it.
An XAF (auditfile) export is not built.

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
