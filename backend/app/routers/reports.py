import csv
import io
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core import nlformat as fmt
from app.core.errors import AppError, not_found
from app.core.time import utcnow
from app.db import get_db
from app.deps import AuthContext, require_any
from app.models.ledger import LedgerAccount
from app.services import documents, reports
from app.services.company import get_company

router = APIRouter(prefix="/reports", tags=["reports"])


def _json(value: Any) -> Any:
    """Money must never become a float in JSON: Decimals go out as "1234.50" strings."""
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    if isinstance(value, dict):
        return {k: _json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(v) for v in value]
    return value


def _period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = date.today()
    df = date_from or date(today.year, 1, 1)
    dt = date_to or today
    if dt < df:
        raise AppError(422, "bad_period", "De einddatum ligt vóór de begindatum.")
    return df, dt


def _csv(rows: list[list[object]], name: str) -> Response:
    buf = io.StringIO()
    buf.write("﻿")
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    for r in rows:
        w.writerow([fmt.money(v, symbol=False) if isinstance(v, Decimal) else (fmt.dmy(v) if isinstance(v, date) else v) for v in r])
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/trial-balance")
def trial_balance(date_from: date | None = None, date_to: date | None = None, format: str = Query("json", pattern="^(json|csv)$"),
                  _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    data = reports.trial_balance(db, *_period(date_from, date_to))
    if format == "csv":
        rows: list[list[object]] = [["Rekening", "Naam", "Begin debet", "Begin credit", "Debet", "Credit", "Eind debet", "Eind credit"]]
        rows += [[r["code"], r["name"], r["opening_debit"], r["opening_credit"], r["debit"], r["credit"], r["closing_debit"],
                  r["closing_credit"]] for r in data["rows"]]
        t = data["totals"]
        rows.append(["", "Totaal", t["opening_debit"], t["opening_credit"], t["debit"], t["credit"], t["closing_debit"], t["closing_credit"]])
        return _csv(rows, f"proefbalans-{data['date_to']}.csv")
    return _json(data)


@router.get("/ledger/{account_id}")
def ledger_card(account_id: int, date_from: date | None = None, date_to: date | None = None,
                format: str = Query("json", pattern="^(json|csv)$"),
                _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    acc = db.get(LedgerAccount, account_id)
    if not acc:
        raise not_found("Grootboekrekening")
    data = reports.ledger_card(db, acc, *_period(date_from, date_to))
    if format == "csv":
        rows: list[list[object]] = [["Datum", "Boeking", "Omschrijving", "Relatie", "Debet", "Credit", "Saldo"],
                                    [data["date_from"], "", "Beginsaldo", "", "", "", data["opening"]]]
        rows += [[l["date"], l["number"], l["description"], l["relation_name"] or "", l["debit"], l["credit"], l["balance"]]
                 for l in data["lines"]]
        return _csv(rows, f"grootboekkaart-{acc.code}.csv")
    return _json(data)


@router.get("/profit-loss")
def profit_loss(date_from: date | None = None, date_to: date | None = None,
                _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return _json(reports.profit_loss(db, *_period(date_from, date_to)))


@router.get("/balance-sheet")
def balance_sheet(as_of: date | None = None, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return _json(reports.balance_sheet(db, as_of or date.today()))


@router.get("/balance-sheet.pdf")
def balance_sheet_pdf(year: int = Query(ge=1990, le=2100), _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    """Balance sheet at year end plus profit and loss for the year, as an attachment for the income tax return."""
    end = min(date(year, 12, 31), date.today())
    company = get_company(db)
    html = documents.render_report_html("report_balance.html", {
        "company": company, "year": year, "as_of": fmt.dmy(end), "is_final": end == date(year, 12, 31),
        "balance": reports.balance_sheet(db, end), "pl": reports.profit_loss(db, date(year, 1, 1), end),
        "previous_pl": reports.profit_loss(db, date(year - 1, 1, 1), date(year - 1, 12, 31)),
        "generated": fmt.dmy(utcnow().date()), "money": fmt.money,
    })
    pdf = documents.html_to_pdf(html)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="balans-en-resultaat-{year}.pdf"'})


@router.get("/aging")
def aging(kind: str = Query("debtors", pattern="^(debtors|creditors)$"), as_of: date | None = None,
          _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return _json(reports.aging(db, kind, as_of or date.today()))


@router.get("/dashboard")
def dashboard(year: int | None = None, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    today = date.today()
    return _json(reports.dashboard(db, year or today.year, today))
