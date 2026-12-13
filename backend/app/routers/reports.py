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
from app.core.money import money_json
from app.core.time import utcnow
from app.db import get_db
from app.deps import AuthContext, require_any
from app.models.ledger import LedgerAccount
from app.services import documents, periods, reports, vat_return
from app.services.company import get_company

router = APIRouter(prefix="/reports", tags=["reports"])


_json = money_json


def _pdf(template: str, filename: str, db: Session, **context: Any) -> Response:
    html = documents.render_report_html(template, {"company": get_company(db), "money": fmt.money, "dmy": fmt.dmy,
                                                   "generated": fmt.dmy(utcnow().date()), **context})
    return Response(documents.html_to_pdf(html), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _table_pdf(db: Session, title: str, subtitle: str, head: list[str], rows: list[list[object]], filename: str,
               numeric_from: int = 1) -> Response:
    """Any tabular report as a simple A4 PDF (same rows as the CSV export)."""
    cells = [[fmt.money(v) if isinstance(v, Decimal) else (fmt.dmy(v) if isinstance(v, date) else ("" if v is None else str(v)))
              for v in r] for r in rows]
    return _pdf("report_table.html", filename, db, title=title, subtitle=subtitle, head=head, rows=cells, numeric_from=numeric_from)


def _fmt_choice() -> Any:
    return Query("json", pattern="^(json|csv|pdf)$")


def _period(date_from: date | None, date_to: date | None, db: Session | None = None) -> tuple[date, date]:
    today = date.today()
    df = date_from or (periods.year_start(db, today) if db else date(today.year, 1, 1))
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
def trial_balance(date_from: date | None = None, date_to: date | None = None, format: str = _fmt_choice(),
                  _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    data = reports.trial_balance(db, *_period(date_from, date_to, db))
    if format != "json":
        rows: list[list[object]] = [["Rekening", "Naam", "Begin debet", "Begin credit", "Debet", "Credit", "Eind debet", "Eind credit"]]
        rows += [[r["code"], r["name"], r["opening_debit"], r["opening_credit"], r["debit"], r["credit"], r["closing_debit"],
                  r["closing_credit"]] for r in data["rows"]]
        t = data["totals"]
        rows.append(["", "Totaal", t["opening_debit"], t["opening_credit"], t["debit"], t["credit"], t["closing_debit"], t["closing_credit"]])
        if format == "pdf":
            return _table_pdf(db, "Proefbalans", f"{fmt.dmy(data['date_from'])} t/m {fmt.dmy(data['date_to'])}", rows[0], rows[1:],
                              f"proefbalans-{data['date_to']}.pdf", numeric_from=2)
        return _csv(rows, f"proefbalans-{data['date_to']}.csv")
    return _json(data)


@router.get("/ledger/{account_id}")
def ledger_card(account_id: int, date_from: date | None = None, date_to: date | None = None,
                format: str = Query("json", pattern="^(json|csv)$"),
                _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    acc = db.get(LedgerAccount, account_id)
    if not acc:
        raise not_found("Grootboekrekening")
    data = reports.ledger_card(db, acc, *_period(date_from, date_to, db))
    if format == "csv":
        rows: list[list[object]] = [["Datum", "Boeking", "Omschrijving", "Relatie", "Debet", "Credit", "Saldo"],
                                    [data["date_from"], "", "Beginsaldo", "", "", "", data["opening"]]]
        rows += [[l["date"], l["number"], l["description"], l["relation_name"] or "", l["debit"], l["credit"], l["balance"]]
                 for l in data["lines"]]
        return _csv(rows, f"grootboekkaart-{acc.code}.csv")
    return _json(data)


def _pl_rows(d: dict[str, Any]) -> list[list[object]]:
    rows: list[list[object]] = []
    for side, title in (("revenue", "Opbrengsten"), ("costs", "Kosten")):
        rows.append([title, "", None, None])
        for g in [g for g in d["groups"] if g["side"] == side]:
            for a in g["accounts"]:
                rows.append([a["code"], a["name"], a["amount"], a.get("previous")])
            rows.append(["", f"Totaal {g['category']}", g["total"], g.get("previous_total")])
    rows.append(["", "Resultaat", d["result"], d["previous"]["result"]])
    return rows


@router.get("/profit-loss")
def profit_loss(date_from: date | None = None, date_to: date | None = None, compare: bool = True, format: str = _fmt_choice(),
                _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    df, dt = _period(date_from, date_to, db)
    d = reports.profit_loss_compare(db, df, dt) if compare or format != "json" else reports.profit_loss(db, df, dt)
    if format == "json":
        return _json(d)
    head = ["Rekening", "Naam", f"{fmt.dmy(df)} t/m {fmt.dmy(dt)}",
            f"{fmt.dmy(d['previous']['date_from'])} t/m {fmt.dmy(d['previous']['date_to'])}"]
    rows = _pl_rows(d)
    if format == "csv":
        return _csv([head] + rows, f"winst-en-verlies-{dt}.csv")
    return _table_pdf(db, "Winst- en verliesrekening", f"{fmt.dmy(df)} t/m {fmt.dmy(dt)}, met vergelijkende cijfers", head, rows,
                      f"winst-en-verlies-{dt}.pdf", numeric_from=2)


@router.get("/balance-sheet")
def balance_sheet(as_of: date | None = None, compare: bool = False, format: str = _fmt_choice(),
                  _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    when = as_of or date.today()
    d = reports.balance_sheet_compare(db, when) if compare or format != "json" else reports.balance_sheet(db, when)
    if format == "json":
        return _json(d)
    head = ["Rekening", "Naam", fmt.dmy(when), fmt.dmy(d["previous"]["as_of"])]
    rows: list[list[object]] = []
    for side, title, total, ptotal in (("assets", "Activa", d["total_assets"], d["previous"]["total_assets"]),
                                       ("liabilities", "Passiva", d["total_liabilities"], d["previous"]["total_liabilities"])):
        rows.append([title, "", None, None])
        for g in d[side]:
            for a in g["accounts"]:
                rows.append([a["code"], a["name"], a["amount"], a["previous"]])
            rows.append(["", f"Totaal {g['category']}", g["total"], g["previous_total"]])
        rows.append(["", f"Totaal {title.lower()}", total, ptotal])
    if format == "csv":
        return _csv([head] + rows, f"balans-{when}.csv")
    return _table_pdf(db, "Balans", f"Per {fmt.dmy(when)}, met vergelijkende cijfers", head, rows, f"balans-{when}.pdf", numeric_from=2)


def _year_for_calendar(db: Session, year: int) -> periods.BookYear:
    y = periods.year_for(db, date(year, 12, 31)) or periods.year_for(db, date(year, 1, 1))
    if not y:
        raise not_found("Boekjaar")
    return y


@router.get("/annual")
def annual(book_year_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return _json(reports.annual_summary(db, book_year_id))


@router.get("/annual.pdf")
def annual_pdf(book_year_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    """Annual fiscal summary: balance sheet and P&L with comparative figures, cost specification, VAT
    per period and debtors/creditors at year end. An attachment for the income tax return."""
    d = reports.annual_summary(db, book_year_id)
    name = d["book_year"]["name"]
    return _pdf("report_balance.html", f"jaaroverzicht-{name}.pdf", db, d=d, year=name)


@router.get("/balance-sheet.pdf")
def balance_sheet_pdf(year: int = Query(ge=1990, le=2100), _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    """Kept for links from phase 4: the annual summary of the book year that ends in `year`."""
    return annual_pdf(_year_for_calendar(db, year).id, _, db)


def _vat_dates(db: Session, period_id: int | None, date_from: date | None, date_to: date | None) -> tuple[date, date, str]:
    if period_id:
        p = db.get(periods.VatPeriod, period_id)
        if not p:
            raise not_found("Btw-tijdvak")
        return p.start_date, p.end_date, p.label
    df, dt = _period(date_from, date_to, db)
    return df, dt, f"{fmt.dmy(df)} t/m {fmt.dmy(dt)}"


@router.get("/vat-return")
def vat_return_report(period_id: int | None = None, date_from: date | None = None, date_to: date | None = None,
                      format: str = _fmt_choice(), _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    df, dt, label = _vat_dates(db, period_id, date_from, date_to)
    d = vat_return.vat_return(db, df, dt)
    d["label"] = label
    if format == "json":
        return _json(d)
    if format == "csv":
        rows: list[list[object]] = [["Rubriek", "Omschrijving", "Omzet", "Omzetbelasting", "Omzet (afgerond)", "Omzetbelasting (afgerond)"]]
        rows += [[r["code"], r["label"], r["net"], r["vat"], r["net_rounded"], r["vat_rounded"]] for r in d["rubrieken"]]
        rows += [["5a", "Verschuldigde omzetbelasting", None, d["5a"], None, d["5a_rounded"]],
                 ["5b", "Voorbelasting", None, d["5b"], None, d["5b_rounded"]],
                 ["5c", "Subtotaal (5a min 5b)", None, d["5c"], None, d["5c_rounded"]],
                 ["", "Totaal te betalen (negatief: terug te vragen)", None, d["total"], None, d["total_rounded"]]]
        return _csv(rows, f"btw-aangifte-{df}-{dt}.csv")
    return _pdf("report_vat.html", f"btw-aangifte-{df}-{dt}.pdf", db, d=d, label=label)


@router.get("/icp")
def icp_report(period_id: int | None = None, date_from: date | None = None, date_to: date | None = None,
               format: str = _fmt_choice(), _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    df, dt, label = _vat_dates(db, period_id, date_from, date_to)
    d = vat_return.icp_overview(db, df, dt)
    d["label"] = label
    if format == "json":
        return _json(d)
    head = ["Land", "Btw-identificatienummer", "Afnemer", "Bedrag", "Afgerond"]
    rows = [[r["country"], r["vat_number"] or "(ontbreekt)", r["relation_name"], r["amount"], r["amount_rounded"]] for r in d["rows"]]
    rows.append(["", "", "Totaal", d["total"], None])
    if format == "csv":
        return _csv([head] + rows, f"icp-opgaaf-{df}-{dt}.csv")
    return _table_pdf(db, "Opgaaf intracommunautaire prestaties (ICP)", label, head, rows, f"icp-opgaaf-{df}-{dt}.pdf", numeric_from=3)


@router.get("/aging")
def aging(kind: str = Query("debtors", pattern="^(debtors|creditors)$"), as_of: date | None = None, format: str = _fmt_choice(),
          _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    when = as_of or date.today()
    d = reports.aging(db, kind, when)
    if format == "json":
        return _json(d)
    labels = {"not_due": "Niet vervallen", "d0_30": "1-30 dagen", "d31_60": "31-60 dagen", "d61_90": "61-90 dagen", "d90_plus": "> 90 dagen"}
    head = ["Relatie"] + list(labels.values()) + ["Totaal"]
    rows = [[r["relation_name"]] + [r[k] for k in labels] + [r["total"]] for r in d["relations"]]
    rows.append(["Totaal"] + [d["totals"][k] for k in labels] + [d["totals"]["total"]])
    title = "Ouderdomsanalyse " + ("debiteuren" if kind == "debtors" else "crediteuren")
    if format == "csv":
        return _csv([head] + rows, f"{title.lower().replace(' ', '-')}-{when}.csv")
    return _table_pdf(db, title, f"Per {fmt.dmy(when)}", head, rows, f"{title.lower().replace(' ', '-')}-{when}.pdf")


@router.get("/dashboard")
def dashboard(year: int | None = None, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    today = date.today()
    return _json(reports.dashboard(db, year or today.year, today))
