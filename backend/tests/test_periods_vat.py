"""Book years (open, close, reopen, locks), VAT periods and the VAT return, ICP overview,
comparisons with the previous year and the annual fiscal summary."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.models.user import Role
from tests.conftest import login
from tests.test_invoices import DE_CUSTOMER, NL_CUSTOMER, finalize, line
from tests.test_journal_purchases import EU_SUPPLIER, SUPPLIER, by_code, entries
from tests.test_settings_vat_ledger import VALID_COMPANY

THIS = date.today().year
LAST = THIS - 1
D_LAST = date(LAST, 5, 15).isoformat()          # a date in the previous year (2nd quarter)


@pytest.fixture
def setup(admin_client):
    c = admin_client
    assert c.put("/api/settings/company", json=VALID_COMPANY).status_code == 200
    rel = c.post("/api/relations", json=NL_CUSTOMER).json()
    de = c.post("/api/relations", json=DE_CUSTOMER).json()
    sup = c.post("/api/relations", json=SUPPLIER).json()
    eu = c.post("/api/relations", json=EU_SUPPLIER).json()
    acc = {a["code"]: a["id"] for a in c.get("/api/ledger-accounts").json()}
    return c, rel, de, sup, eu, acc


def year(c, start, end, **kw):
    return c.post("/api/book-years", json={"start_date": start, "end_date": end, **kw})


def sale(c, rel, lines, on):
    r = c.post("/api/invoices", json={"relation_id": rel["id"], "invoice_date": on, "lines": lines})
    assert r.status_code == 201, r.text
    return finalize(c, r.json())


def purchase(c, sup, acc, lines, on, number):
    r = c.post("/api/purchase-invoices", json={"relation_id": sup["id"], "supplier_invoice_number": number, "invoice_date": on,
                                               "lines": lines})
    assert r.status_code == 201, r.text
    r = c.post(f"/api/purchase-invoices/{r.json()['id']}/book")
    assert r.status_code == 200, r.text
    return r.json()


def memorial(c, on, lines, desc="Correctie"):
    return c.post("/api/journal-entries", json={"entry_date": on, "description": desc, "lines": lines})


def last_year_setup(c, rel, de, sup, eu, acc):
    """Previous book year with sales (high, low, ICP), a domestic purchase and an EU reverse-charge purchase."""
    assert year(c, f"{LAST}-01-01", f"{LAST}-12-31").status_code == 201
    sale(c, rel, [line("Advies", "10", "100.00", "HOOG"), line("Boek", "2", "50.00", "LAAG")], D_LAST)   # 1000 + 210, 100 + 9
    sale(c, de, [line("Consult", "1", "800.00", "ICP")], D_LAST)                                          # 3b 800
    purchase(c, sup, acc, [{"description": "Papier", "net_amount": "200.00", "vat_code": "HOOG", "account_id": acc["4400"]}],
             D_LAST, "INK-1")                                                                             # 5b 42
    purchase(c, eu, acc, [{"description": "Software", "net_amount": "300.00", "vat_code": "ICP", "account_id": acc["4400"]}],
             D_LAST, "EU-1")                                                                              # 4b 300 / 63


# ---- Book years ------------------------------------------------------------------------

def test_years_are_created_automatically_and_validated(setup):
    c, rel, *_ = setup
    sale(c, rel, [line()], date.today().isoformat())   # first booking opens the current year
    years = c.get("/api/book-years").json()
    assert [y["name"] for y in years] == [str(THIS)] and years[0]["status"] == "open"
    detail = c.get(f"/api/book-years/{years[0]['id']}").json()
    assert len(detail["vat_periods"]) == 4 and detail["vat_periods"][0]["label"] == f"1e kwartaal {THIS}"
    # A gap, an overlap or an overly long year is refused; a broken (longer) first year is fine.
    assert year(c, f"{THIS + 1}-02-01", f"{THIS + 1}-12-31").status_code == 422
    assert year(c, f"{THIS}-06-01", f"{THIS + 1}-05-31").status_code == 409
    assert year(c, f"{LAST - 2}-01-01", f"{LAST}-12-31").status_code == 422
    r = year(c, f"{LAST - 1}-07-01", f"{LAST}-12-31")
    assert r.status_code == 201 and r.json()["name"] == f"{LAST - 1}-{LAST}"
    assert [p["label"] for p in r.json()["vat_periods"]][:2] == [f"3e kwartaal {LAST - 1}", f"4e kwartaal {LAST - 1}"]


def test_booking_after_the_last_year_opens_the_next(setup, db):
    from app.services import periods
    c, rel, *_ , acc = setup
    sale(c, rel, [line()], date.today().isoformat())
    assert periods.lock_problem(db, date(THIS + 1, 1, 10), touches_vat=True) is None
    db.commit()
    assert [y["name"] for y in c.get("/api/book-years").json()] == [str(THIS + 1), str(THIS)]
    # Before the first year: refused with a clear message
    r = memorial(c, f"{LAST - 5}-01-01", [{"account_id": acc["1100"], "debit": "1.00"}, {"account_id": acc["0500"], "credit": "1.00"}])
    assert r.status_code == 409 and "eerste boekjaar" in r.json()["detail"]["message"]


def test_close_checklist_close_lock_and_reopen(setup, db, role_client):
    c, rel, de, sup, eu, acc = setup
    last_year_setup(c, rel, de, sup, eu, acc)
    memorial(c, D_LAST, [{"account_id": acc["0510"], "debit": "500.00"}, {"account_id": acc["1100"], "credit": "500.00"}], "Privé-opname")
    concept = c.post("/api/invoices", json={"relation_id": rel["id"], "invoice_date": D_LAST, "lines": [line()]}).json()
    y = next(x for x in c.get("/api/book-years").json() if x["name"] == str(LAST))
    checks = {k["key"]: k for k in c.get(f"/api/book-years/{y['id']}").json()["checklist"]}
    assert not checks["no_sales_concepts"]["ok"] and not checks["vat_filed"]["ok"] and checks["trial_balance"]["ok"]
    r = c.post(f"/api/book-years/{y['id']}/close")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "checklist"

    c.delete(f"/api/invoices/{concept['id']}")
    for p in c.get(f"/api/book-years/{y['id']}").json()["vat_periods"]:
        assert c.post(f"/api/vat-periods/{p['id']}/file").status_code == 200
    expected_result = Decimal("1000") + Decimal("100") + Decimal("800") - Decimal("200") - Decimal("300")
    assert Decimal(c.get(f"/api/book-years/{y['id']}").json()["result"]) == expected_result

    # Only the admin may close
    boekhouder = role_client(Role.BOEKHOUDER)
    assert boekhouder.post(f"/api/book-years/{y['id']}/close").status_code == 403
    assert login(c, "admin@example.nl").status_code == 200
    r = c.post(f"/api/book-years/{y['id']}/close")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "closed" and r.json()["closing_entry_id"]

    closing = next(e for e in entries(c, journal="closing"))
    codes = by_code(closing)
    assert codes["8000"] == Decimal("1000.00") and codes["8050"] == Decimal("800.00") and codes["4400"] == Decimal("-500.00")
    assert codes["0510"] == Decimal("-500.00")                                       # private withdrawals closed too
    assert codes["0500"] == -(expected_result - Decimal("500"))                      # result minus private to equity

    # P&L for the closed year still shows the year's figures; the balance sheet has it in equity.
    pl = c.get(f"/api/reports/profit-loss?date_from={LAST}-01-01&date_to={LAST}-12-31").json()
    assert Decimal(pl["result"]) == expected_result
    bs = c.get(f"/api/reports/balance-sheet?as_of={LAST}-12-31").json()
    assert bs["balanced"] and bs["year_closed"]
    eq = next(g for g in bs["liabilities"] if g["category"] == "Eigen vermogen")
    assert not any(a["name"].startswith("Resultaat") for a in eq["accounts"])
    assert Decimal(next(a for a in eq["accounts"] if a["code"] == "0500")["amount"]) == expected_result - Decimal("500")
    # The new year starts with the closing balance (no double counting) and a zero result.
    bs_new = c.get(f"/api/reports/balance-sheet?as_of={THIS}-01-01").json()
    assert bs_new["total_assets"] == bs["total_assets"] and Decimal(bs_new["result_current_year"]) == 0

    # Locked: no bookings in the closed year, also not straight into the database.
    r = memorial(c, D_LAST, [{"account_id": acc["1100"], "debit": "1.00"}, {"account_id": acc["0500"], "credit": "1.00"}])
    assert r.status_code == 409 and "afgesloten" in r.json()["detail"]["message"]
    inv = c.post("/api/invoices", json={"relation_id": rel["id"], "invoice_date": D_LAST, "lines": [line()]}).json()
    assert any("afgesloten" in p for p in c.get(f"/api/invoices/{inv['id']}").json()["problems"])
    with pytest.raises(Exception):
        db.execute(text("INSERT INTO journal_entries (number, journal, entry_date, description) "
                        f"VALUES ('X1', 'memorial', '{D_LAST}', 'x')"))
    db.rollback()

    # Reopen: admin only, with a reason; the closing entry is reversed.
    assert c.post(f"/api/book-years/{y['id']}/reopen", json={"reason": "kort"}).status_code == 422
    r = c.post(f"/api/book-years/{y['id']}/reopen", json={"reason": "Correctie afschrijving"})
    assert r.status_code == 200 and r.json()["status"] == "open"
    assert len(entries(c, journal="closing")) == 2
    audit = c.get("/api/audit-log?entity_type=book_year").json()["items"]
    assert any(a["action"] == "reopen" and "Correctie afschrijving" in (a["note"] or "") for a in audit)
    bs = c.get(f"/api/reports/balance-sheet?as_of={LAST}-12-31").json()
    eq = next(g for g in bs["liabilities"] if g["category"] == "Eigen vermogen")
    assert any(a["name"].startswith("Resultaat boekjaar") and Decimal(a["amount"]) == expected_result for a in eq["accounts"])


def test_years_close_in_order(setup):
    c, rel, *_ = setup
    assert year(c, f"{LAST}-01-01", f"{LAST}-12-31").status_code == 201
    sale(c, rel, [line()], date.today().isoformat())
    this = next(x for x in c.get("/api/book-years").json() if x["name"] == str(THIS))
    checks = {k["key"]: k for k in c.get(f"/api/book-years/{this['id']}").json()["checklist"]}
    assert not checks["previous_closed"]["ok"]


# ---- VAT periods and the VAT return ------------------------------------------------------

def test_vat_return_rubrieken_rounding_and_click_through(setup):
    c, rel, de, sup, eu, acc = setup
    last_year_setup(c, rel, de, sup, eu, acc)
    # NL reverse-charge purchase (2a) and a memorial correction on input VAT
    purchase(c, sup, acc, [{"description": "Onderaanneming", "net_amount": "150.55", "vat_code": "VERLEGD_NL", "account_id": acc["4400"]}],
             D_LAST, "INK-2")
    assert memorial(c, D_LAST, [{"account_id": acc["1400"], "debit": "0.50"}, {"account_id": acc["4400"], "credit": "0.50"}]).status_code == 201
    q2 = next(p for p in c.get("/api/vat-periods").json() if p["label"] == f"2e kwartaal {LAST}")
    r = c.get(f"/api/reports/vat-return?period_id={q2['id']}").json()
    box = {x["code"]: x for x in r["rubrieken"]}
    assert (box["1a"]["net"], box["1a"]["vat"]) == ("1000.00", "210.00")
    assert (box["1b"]["net"], box["1b"]["vat"]) == ("100.00", "9.00")
    assert box["3b"]["net"] == "800.00" and box["3b"]["vat"] is None
    assert (box["4b"]["net"], box["4b"]["vat"]) == ("300.00", "63.00")
    assert (box["2a"]["net"], box["2a"]["vat"]) == ("150.55", "31.62") and box["2a"]["net_rounded"] == "150.00"
    assert r["5a"] == "313.62"                         # 210 + 9 + 31.62 + 63
    assert r["5b"] == "137.12"                         # 42 + 63 + 31.62 + 0.50 correction
    assert r["5b_rounded"] == "138.00" and r["5a_rounded"] == "313.00" and r["total_rounded"] == "175.00"
    assert r["ledger"]["matches"], r["ledger"]
    assert [i["number"] for i in box["1a"]["items"]] == [f"{LAST}-0001"]
    assert any(i["kind"] == "journal_entry" for i in r["5b_items"])
    # Other quarters are empty
    q1 = next(p for p in c.get("/api/vat-periods").json() if p["label"] == f"1e kwartaal {LAST}")
    assert c.get(f"/api/reports/vat-return?period_id={q1['id']}").json()["5a"] == "0.00"
    # Exports
    csv = c.get(f"/api/reports/vat-return?period_id={q2['id']}&format=csv")
    assert csv.status_code == 200 and "1a;Leveringen/diensten belast met hoog tarief;1.000,00;210,00" in csv.text
    pdf = c.get(f"/api/reports/vat-return?period_id={q2['id']}&format=pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


def test_filing_a_vat_period_settles_and_locks(setup, role_client):
    c, rel, de, sup, eu, acc = setup
    last_year_setup(c, rel, de, sup, eu, acc)
    q2 = next(p for p in c.get("/api/vat-periods").json() if p["label"] == f"2e kwartaal {LAST}")
    r = c.post(f"/api/vat-periods/{q2['id']}/file")
    assert r.status_code == 200 and r.json()["status"] == "filed"
    settle = next(e for e in entries(c, journal="memorial") if e["description"].startswith("Btw-aangifte"))
    codes = by_code(settle)
    assert codes["1450"] == Decimal("-177.00")         # 5a 282 (210 + 9 + 63) minus 5b 105 (42 + 63)
    assert codes["1410"] == Decimal("210.00") and codes["1400"] == Decimal("-105.00")
    # The return itself is unchanged by the settlement entry
    assert c.get(f"/api/reports/vat-return?period_id={q2['id']}").json()["5a"] == "282.00"
    # Locked for VAT bookings, not for payments
    inv = c.post("/api/invoices", json={"relation_id": rel["id"], "invoice_date": D_LAST, "lines": [line()]}).json()
    r = c.post(f"/api/invoices/{inv['id']}/finalize")
    assert r.status_code == 422 and any("btw-aangifte" in p for p in r.json()["detail"].get("problems", [r.json()["detail"]["message"]]))
    first = next(i for i in c.get("/api/invoices?page_size=10").json()["items"] if i["total_gross"] == "1319.00")
    r = c.post(f"/api/invoices/{first['id']}/payments", json={"payment_date": D_LAST, "amount": "10.00"})
    assert r.status_code == 201, r.text
    # A period that has not ended cannot be filed; reopening needs the admin and a reason
    assert year(c, f"{THIS}-01-01", f"{THIS}-12-31").status_code == 201
    current = next(p for p in c.get("/api/vat-periods").json() if not p["ended"])
    assert c.post(f"/api/vat-periods/{current['id']}/file").status_code == 409
    assert role_client(Role.BOEKHOUDER).post(f"/api/vat-periods/{q2['id']}/reopen", json={"reason": "Suppletie nodig"}).status_code == 403
    assert login(c, "admin@example.nl").status_code == 200
    r = c.post(f"/api/vat-periods/{q2['id']}/reopen", json={"reason": "Suppletie nodig"})
    assert r.status_code == 200 and r.json()["status"] == "open"
    assert sum(by_code(e).get("1450", Decimal(0)) for e in entries(c, journal="memorial")) == 0


def test_icp_overview(setup):
    c, rel, de, sup, eu, acc = setup
    last_year_setup(c, rel, de, sup, eu, acc)
    sale(c, de, [line("Consult", "1", "200.00", "ICP"), line("Overig", "1", "10.00", "HOOG")], D_LAST)
    r = c.get(f"/api/reports/icp?date_from={LAST}-01-01&date_to={LAST}-12-31").json()
    assert len(r["rows"]) == 1
    row = r["rows"][0]
    assert (row["country"], row["vat_number"], row["amount"]) == ("DE", "DE123456789", "1000.00") and len(row["invoices"]) == 2
    csv = c.get(f"/api/reports/icp?date_from={LAST}-01-01&date_to={LAST}-12-31&format=csv")
    assert "DE;DE123456789;Kunde GmbH;1.000,00" in csv.text


# ---- Comparisons and the annual summary --------------------------------------------------

def test_profit_loss_and_balance_compare_with_previous_year(setup):
    c, rel, de, sup, eu, acc = setup
    last_year_setup(c, rel, de, sup, eu, acc)
    sale(c, rel, [line("Advies", "1", "400.00", "HOOG")], date.today().isoformat())
    pl = c.get(f"/api/reports/profit-loss?date_from={THIS}-01-01&date_to={THIS}-12-31").json()
    assert pl["previous"]["date_from"] == f"{LAST}-01-01" and pl["previous"]["result"] == "1400.00"
    omzet = next(g for g in pl["groups"] if g["category"] == "Omzet")
    high = next(a for a in omzet["accounts"] if a["code"] == "8000")
    assert (high["amount"], high["previous"]) == ("400.00", "1000.00")
    bs = c.get(f"/api/reports/balance-sheet?as_of={THIS}-12-31&compare=true").json()
    assert bs["previous"]["as_of"] == f"{LAST}-12-31"
    eq = next(g for g in bs["liabilities"] if g["category"] == "Eigen vermogen")
    assert any(a["name"] == "Resultaat voorgaande boekjaren (nog niet afgesloten)" for a in eq["accounts"])
    for fmt in ("csv", "pdf"):
        assert c.get(f"/api/reports/profit-loss?format={fmt}").status_code == 200
        assert c.get(f"/api/reports/balance-sheet?format={fmt}").status_code == 200
        assert c.get(f"/api/reports/trial-balance?format={fmt}").status_code == 200
        assert c.get(f"/api/reports/aging?kind=creditors&format={fmt}").status_code == 200


def test_trial_balance_balances_with_an_unclosed_previous_year(setup):
    c, rel, de, sup, eu, acc = setup
    last_year_setup(c, rel, de, sup, eu, acc)
    sale(c, rel, [line()], date.today().isoformat())
    tb = c.get(f"/api/reports/trial-balance?date_from={THIS}-01-01&date_to={THIS}-12-31").json()
    assert tb["balanced"] and tb["totals"]["opening_debit"] == tb["totals"]["opening_credit"]
    assert tb["rows"][0]["name"].startswith("Resultaat voorgaande boekjaren")


def test_annual_summary(setup):
    c, rel, de, sup, eu, acc = setup
    last_year_setup(c, rel, de, sup, eu, acc)
    y = next(x for x in c.get("/api/book-years").json() if x["name"] == str(LAST))
    d = c.get(f"/api/reports/annual?book_year_id={y['id']}").json()
    assert d["is_final"] and not d["closed"]
    assert d["profit_loss"]["result"] == "1400.00"
    assert d["vat"]["5a"] == "282.00" and len(d["vat"]["periods"]) == 4
    assert d["debtors"]["total"] == "2119.00"            # 1210 + 109 + 800, all unpaid
    pdf = c.get(f"/api/reports/annual.pdf?book_year_id={y['id']}")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert c.get(f"/api/reports/balance-sheet.pdf?year={LAST}").status_code == 200
