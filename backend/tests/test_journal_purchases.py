"""Phase 4: journal engine, purchase invoices, ledger reports."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models.journal import JournalEntry
from app.models.ledger import LedgerAccount
from app.models.user import Role
from tests.test_invoices import NL_CUSTOMER, TODAY, finalize, line, make_invoice
from tests.test_settings_vat_ledger import VALID_COMPANY

SUPPLIER = {"code": "L1", "name": "Kantoorgigant BV", "is_customer": False, "is_supplier": True, "customer_type": "nl",
            "country": "NL", "addresses": [{"kind": "billing", "street": "Industrieweg 9", "postal_code": "3542AD",
                                             "city": "Utrecht", "country": "NL"}]}
EU_SUPPLIER = {"name": "Software GmbH", "is_customer": False, "is_supplier": True, "customer_type": "eu_business",
               "country": "DE", "vat_number": "DE123456789"}


@pytest.fixture
def setup(admin_client, db):
    c = admin_client
    assert c.put("/api/settings/company", json=VALID_COMPANY).status_code == 200
    rel = c.post("/api/relations", json=NL_CUSTOMER).json()
    sup = c.post("/api/relations", json=SUPPLIER).json()
    acc = {a["code"]: a["id"] for a in c.get("/api/ledger-accounts").json()}
    return c, rel, sup, acc


def entries(c, **params):
    return c.get("/api/journal-entries", params={"page_size": 200, **params}).json()["items"]


def entry_for(c, link):
    return next(e for e in entries(c) if e["source_link"] == link and not e["reverses_entry_id"])


def by_code(entry):
    out: dict[str, Decimal] = {}
    for l in entry["lines"]:
        out[l["account_code"]] = out.get(l["account_code"], Decimal(0)) + Decimal(l["debit"]) - Decimal(l["credit"])
    return out


def assert_all_balanced(db):
    """Fire the deferred database balance check now instead of at commit."""
    db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    db.execute(text("SET CONSTRAINTS ALL DEFERRED"))


def purchase(c, sup, acc, lines=None, number="INK-1", **kw):
    body = {"relation_id": sup["id"], "supplier_invoice_number": number, "invoice_date": TODAY,
            "lines": lines or [{"description": "Papier", "net_amount": "100.00", "vat_code": "HOOG", "account_id": acc["4400"]}], **kw}
    r = c.post("/api/purchase-invoices", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def book(c, inv):
    r = c.post(f"/api/purchase-invoices/{inv['id']}/book")
    assert r.status_code == 200, r.text
    return r.json()


# ---- Sales -> journal ---------------------------------------------------------------

def test_sales_invoice_payment_and_credit_are_booked(setup, db):
    c, rel, _, acc = setup
    inv = finalize(c, make_invoice(c, rel, [line(), line("Boek", "1", "20.00", "LAAG")]))  # 200 + 42, 20 + 1.80
    e = entry_for(c, f"/facturen/{inv['id']}")
    assert e["journal"] == "sales" and e["number"] == f"VK{date.today().year}-0001"
    assert by_code(e) == {"1300": Decimal("263.80"), "8000": Decimal("-200.00"), "8010": Decimal("-20.00"),
                          "1410": Decimal("-42.00"), "1420": Decimal("-1.80")}
    c.post(f"/api/invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "100.00"})
    pay = next(x for x in entries(c, journal="bank"))
    assert by_code(pay) == {"1100": Decimal("100.00"), "1300": Decimal("-100.00")}
    finalize(c, c.post(f"/api/invoices/{inv['id']}/credit").json())
    credit = [x for x in entries(c, journal="sales") if x["description"].startswith("Creditfactuur")][0]
    assert by_code(credit) == {"1300": Decimal("-263.80"), "8000": Decimal("200.00"), "8010": Decimal("20.00"),
                               "1410": Decimal("42.00"), "1420": Decimal("1.80")}
    c.post(f"/api/invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "-100.00", "method": "cash"})
    refund = entries(c, journal="cash")[0]
    assert by_code(refund) == {"1000": Decimal("-100.00"), "1300": Decimal("100.00")}
    tb = c.get("/api/reports/trial-balance").json()
    assert tb["balanced"]
    debtors = next(r for r in tb["rows"] if r["code"] == "1300")
    assert debtors["closing_debit"] == "0.00" and debtors["closing_credit"] == "0.00"
    assert_all_balanced(db)


def test_icp_and_export_sales_use_their_revenue_accounts(setup):
    c, _, _, _ = setup
    de = c.post("/api/relations", json={"name": "Kunde GmbH", "customer_type": "eu_business", "country": "DE",
                                        "vat_number": "DE123456789", "addresses": [{"kind": "billing", "street": "Hauptstr. 1",
                                        "postal_code": "10115", "city": "Berlin", "country": "DE"}]}).json()
    inv = finalize(c, make_invoice(c, de, [line(vat="ICP")]))
    assert by_code(entry_for(c, f"/facturen/{inv['id']}")) == {"1300": Decimal("200.00"), "8050": Decimal("-200.00")}


def test_backfill_is_idempotent(setup, db):
    from app.services.journal_hooks import backfill
    c, rel, _, _ = setup
    finalize(c, make_invoice(c, rel))
    assert backfill(db) == 0


# ---- Purchases ----------------------------------------------------------------------

def test_purchase_standard_vat_booking_and_immutability(setup, db):
    c, _, sup, acc = setup
    inv = purchase(c, sup, acc)
    assert inv["status"] == "concept" and inv["total_gross"] == "121.00" and inv["problems"] == []
    assert inv["due_date"] == (date.today() + timedelta(days=14)).isoformat()
    inv = book(c, inv)
    assert inv["status"] == "open" and inv["journal_entry_id"]
    e = c.get(f"/api/journal-entries/{inv['journal_entry_id']}").json()
    assert e["journal"] == "purchase"
    assert by_code(e) == {"1600": Decimal("-121.00"), "4400": Decimal("100.00"), "1400": Decimal("21.00")}
    body = {"relation_id": sup["id"], "supplier_invoice_number": "INK-1", "invoice_date": TODAY, "lines": []}
    assert c.put(f"/api/purchase-invoices/{inv['id']}", json=body).status_code == 409
    assert c.delete(f"/api/purchase-invoices/{inv['id']}").status_code == 409
    for sql in (f"UPDATE purchase_invoices SET total_gross = 1 WHERE id = {inv['id']}",
                f"DELETE FROM purchase_invoices WHERE id = {inv['id']}",
                f"UPDATE journal_lines SET debit = 1 WHERE entry_id = {e['id']}",
                f"DELETE FROM journal_entries WHERE id = {e['id']}"):
        with pytest.raises(DBAPIError):
            with db.begin_nested():
                db.execute(text(sql))
    assert_all_balanced(db)


def test_duplicate_supplier_invoice_number_refused(setup):
    c, _, sup, acc = setup
    purchase(c, sup, acc)
    body = {"relation_id": sup["id"], "supplier_invoice_number": "INK-1", "invoice_date": TODAY,
            "lines": [{"description": "x", "net_amount": "1.00", "vat_code": "HOOG", "account_id": acc["4400"]}]}
    r = c.post("/api/purchase-invoices", json=body)
    assert r.status_code == 409 and "al ingevoerd" in r.json()["detail"]["message"]


def test_reverse_charge_eu_supplier_books_payable_and_deductible_vat(setup):
    c, _, _, acc = setup
    eu = c.post("/api/relations", json=EU_SUPPLIER).json()
    inv = book(c, purchase(c, eu, acc, [{"description": "Licentie", "net_amount": "200.00", "vat_code": "ICP",
                                         "account_id": acc["4420"]}]))
    assert inv["total_gross"] == "200.00" and inv["total_vat"] == "0.00" and inv["total_reverse_vat"] == "42.00"
    e = c.get(f"/api/journal-entries/{inv['journal_entry_id']}").json()
    assert by_code(e) == {"1600": Decimal("-200.00"), "4420": Decimal("200.00"), "1430": Decimal("-42.00"), "1400": Decimal("42.00")}


def test_reverse_charge_at_low_rate(setup):
    c, _, sup, acc = setup
    inv = purchase(c, sup, acc, [{"description": "Boeken", "net_amount": "100.00", "vat_code": "VERLEGD_NL",
                                  "reverse_rate_code": "LAAG", "account_id": acc["4530"]}])
    assert inv["total_reverse_vat"] == "9.00" and inv["lines"][0]["vat_percentage"] == "9.00"


def test_kor_makes_input_vat_a_cost(setup):
    c, _, sup, acc = setup
    assert c.put("/api/settings/company", json={**VALID_COMPANY, "kor_enabled": True}).status_code == 200
    inv = book(c, purchase(c, sup, acc))
    e = c.get(f"/api/journal-entries/{inv['journal_entry_id']}").json()
    assert by_code(e) == {"1600": Decimal("-121.00"), "4400": Decimal("121.00")}


def test_vat_override_within_cents_and_check(setup):
    c, _, sup, acc = setup
    inv = purchase(c, sup, acc, [{"description": "a", "net_amount": "10.04", "vat_code": "HOOG", "vat_amount": "2.10",
                                  "account_id": acc["4400"]}])
    assert inv["total_vat"] == "2.10" and inv["problems"] == []
    bad = purchase(c, sup, acc, [{"description": "a", "net_amount": "100.00", "vat_code": "HOOG", "vat_amount": "9.00",
                                  "account_id": acc["4400"]}], number="INK-2")
    assert any("btw-bedrag wijkt" in p for p in bad["problems"])
    assert c.post(f"/api/purchase-invoices/{bad['id']}/book").status_code == 422


def test_purchase_line_rules(setup):
    c, _, sup, acc = setup
    inv = purchase(c, sup, acc, [{"description": "x", "net_amount": "10.00", "vat_code": "HOOG", "account_id": acc["8000"]},
                                 {"description": "y", "net_amount": "10.00", "vat_code": "HOOG", "account_id": acc["1300"]}])
    assert any("omzetrekening" in p for p in inv["problems"]) and any("kan niet op een inkoopregel" in p for p in inv["problems"])
    customer_only = c.post("/api/relations", json={**NL_CUSTOMER, "code": "K7"}).json()
    r = c.post("/api/purchase-invoices", json={"relation_id": customer_only["id"], "supplier_invoice_number": "X",
                                               "invoice_date": TODAY, "lines": []})
    assert r.status_code == 422


def test_purchase_payments_reversal_and_status(setup):
    c, _, sup, acc = setup
    inv = book(c, purchase(c, sup, acc))
    pay = lambda amount: c.post(f"/api/purchase-invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": amount})  # noqa: E731
    assert pay("200.00").status_code == 422
    r = pay("21.00")
    assert r.status_code == 201 and r.json()["status"] == "partially_paid"
    pid = r.json()["payments"][0]["id"]
    r = c.post(f"/api/purchase-invoices/{inv['id']}/payments/{pid}/reverse")
    assert r.json()["status"] == "open" and r.json()["open_amount"] == "121.00"
    assert c.post(f"/api/purchase-invoices/{inv['id']}/payments/{pid}/reverse").status_code == 409
    assert pay("121.00").json()["status"] == "paid"
    bank = entries(c, journal="bank")
    assert len(bank) == 3 and by_code(bank[0]) == {"1600": Decimal("121.00"), "1100": Decimal("-121.00")}


def test_supplier_credit_note_is_negative(setup):
    c, _, sup, acc = setup
    inv = book(c, purchase(c, sup, acc, [{"description": "Retour", "net_amount": "-50.00", "vat_code": "HOOG",
                                          "account_id": acc["4400"]}], number="CN-1"))
    assert inv["total_gross"] == "-60.50" and inv["status"] == "open"
    e = c.get(f"/api/journal-entries/{inv['journal_entry_id']}").json()
    assert by_code(e) == {"1600": Decimal("60.50"), "4400": Decimal("-50.00"), "1400": Decimal("-10.50")}
    r = c.post(f"/api/purchase-invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "-60.50"})
    assert r.json()["status"] == "paid"


def test_purchase_stock_line(setup):
    c, _, sup, acc = setup
    item = c.post("/api/items", json={"sku": "BOEK", "name": "Boek", "sales_price": "20.00", "vat_code": "LAAG",
                                      "track_stock": True}).json()
    book(c, purchase(c, sup, acc, [{"description": "Boeken", "net_amount": "100.00", "vat_code": "LAAG", "account_id": acc["3000"],
                                    "item_id": item["id"], "quantity": "10"}]))
    assert c.get(f"/api/items/{item['id']}").json()["stock_quantity"] == "10.000"


PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def test_document_upload_rules(setup):
    c, _, sup, acc = setup
    inv = purchase(c, sup, acc)
    r = c.post(f"/api/purchase-invoices/{inv['id']}/document", files={"file": ("x.svg", b"<svg/>", "image/svg+xml")})
    assert r.status_code == 415
    r = c.post(f"/api/purchase-invoices/{inv['id']}/document", files={"file": ("factuur.pdf", PDF, "application/pdf")})
    assert r.status_code == 200 and r.json()["has_document"] and r.json()["document_mime"] == "application/pdf"
    r = c.get(f"/api/purchase-invoices/{inv['id']}/document")
    assert r.content == PDF and r.headers["content-type"] == "application/pdf"
    book(c, inv)
    r = c.post(f"/api/purchase-invoices/{inv['id']}/document", files={"file": ("nieuw.pdf", PDF, "application/pdf")})
    assert r.status_code == 409
    other = book(c, purchase(c, sup, acc, number="INK-9"))
    r = c.post(f"/api/purchase-invoices/{other['id']}/document", files={"file": ("later.pdf", PDF, "application/pdf")})
    assert r.status_code == 200 and r.json()["has_document"]


def test_purchases_need_finance_role(setup, role_client):
    c, _, sup, acc = setup
    c.post("/api/auth/logout")
    m = role_client(Role.MEDEWERKER)
    body = {"relation_id": sup["id"], "supplier_invoice_number": "Z", "invoice_date": TODAY, "lines": []}
    assert m.post("/api/purchase-invoices", json=body).status_code == 403
    assert m.post("/api/journal-entries", json={}).status_code in (403, 422)
    assert m.get("/api/purchase-invoices").status_code == 200


# ---- Memorial entries ----------------------------------------------------------------

def test_memorial_entry_must_balance_and_reverse(setup, db):
    c, _, _, acc = setup
    body = {"entry_date": TODAY, "description": "Privéstorting", "lines": [
        {"account_id": acc["1100"], "debit": "500.00"}, {"account_id": acc["0520"], "credit": "400.00"}]}
    r = c.post("/api/journal-entries", json=body)
    assert r.status_code == 422 and "niet in evenwicht" in r.json()["detail"]["message"]
    body["lines"][1]["credit"] = "500.00"
    r = c.post("/api/journal-entries", json=body)
    assert r.status_code == 201 and r.json()["number"] == f"MEM{date.today().year}-0001"
    bad = c.post("/api/journal-entries", json={**body, "lines": [{"account_id": acc["1100"], "debit": "1", "credit": "1"},
                                                                {"account_id": acc["0520"], "credit": "1"}]})
    assert bad.status_code == 422
    eid = r.json()["id"]
    rev = c.post(f"/api/journal-entries/{eid}/reverse", json={"reason": "Dubbel geboekt"})
    assert rev.status_code == 201 and by_code(rev.json()) == {"1100": Decimal("-500.00"), "0520": Decimal("500.00")}
    assert c.post(f"/api/journal-entries/{eid}/reverse", json={"reason": "Nog eens"}).status_code == 409
    assert c.get(f"/api/journal-entries/{eid}").json()["reversed_by_id"] == rev.json()["id"]
    debtor = c.post("/api/journal-entries", json={**body, "lines": [{"account_id": acc["1300"], "debit": "5"},
                                                                    {"account_id": acc["8900"], "credit": "5"}]})
    assert debtor.status_code == 422 and "relatie" in debtor.json()["detail"]["message"]
    assert_all_balanced(db)


def test_database_refuses_unbalanced_entry(db):
    acc = db.scalars(select(LedgerAccount.id).order_by(LedgerAccount.id).limit(2)).all()
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(text("INSERT INTO journal_entries (number, journal, entry_date, description) "
                            "VALUES ('TEST-1', 'memorial', current_date, 'x')"))
            eid = db.scalar(select(JournalEntry.id).where(JournalEntry.number == "TEST-1"))
            db.execute(text(f"INSERT INTO journal_lines (entry_id, account_id, description, debit, credit) VALUES "
                            f"({eid}, {acc[0]}, '', 10, 0), ({eid}, {acc[1]}, '', 0, 9)"))
            db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))


# ---- Reports -------------------------------------------------------------------------

def test_reports(setup):
    c, rel, sup, acc = setup
    inv = finalize(c, make_invoice(c, rel))   # 200 + 42
    c.post(f"/api/invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "242.00"})
    book(c, purchase(c, sup, acc))            # 100 + 21
    c.post("/api/journal-entries", json={"entry_date": TODAY, "description": "Inbreng", "lines": [
        {"account_id": acc["1100"], "debit": "1000.00"}, {"account_id": acc["0500"], "credit": "1000.00"}]})
    pl = c.get("/api/reports/profit-loss").json()
    assert pl["revenue"] == "200.00" and pl["costs"] == "100.00" and pl["result"] == "100.00"
    bs = c.get("/api/reports/balance-sheet").json()
    assert bs["balanced"] and bs["total_assets"] == bs["total_liabilities"] == "1242.00"
    assert bs["result_current_year"] == "100.00"
    card = c.get(f"/api/reports/ledger/{acc['1100']}").json()
    assert card["opening"] == "0.00" and card["closing"] == "1242.00" and len(card["lines"]) == 2
    assert card["lines"][-1]["balance"] == "1242.00"
    csv = c.get(f"/api/reports/ledger/{acc['1100']}", params={"format": "csv"})
    assert csv.status_code == 200 and "Beginsaldo" in csv.text and "1.242,00" in csv.text
    aging = c.get("/api/reports/aging", params={"kind": "creditors"}).json()
    assert aging["totals"]["total"] == "121.00" and aging["relations"][0]["not_due"] == "121.00"
    assert c.get("/api/reports/aging", params={"kind": "debtors"}).json()["totals"]["total"] == "0.00"
    dash = c.get("/api/reports/dashboard").json()
    month = dash["months"][date.today().month - 1]
    assert month["revenue"] == "200.00" and month["costs"] == "100.00"
    assert dash["payables"] == "121.00" and dash["receivables"] == "0.00" and dash["vat_balance"] == "21.00"
    pdf = c.get("/api/reports/balance-sheet.pdf", params={"year": date.today().year})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_supplier_page_shows_purchases_and_payable(setup):
    c, _, sup, acc = setup
    inv = book(c, purchase(c, sup, acc))
    c.post(f"/api/purchase-invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "21.00"})
    tl = c.get(f"/api/relations/{sup['id']}/timeline").json()
    assert tl["balance"]["payable_open"] == "100.00"
    types = {i["type"] for i in tl["items"]}
    assert {"purchase_invoice", "purchase_payment"} <= types
    assert any(i["link"] == f"/inkoop/{inv['id']}" for i in tl["items"])
    # A supplier with booked invoices falls under the bewaarplicht and cannot be deleted.
    assert c.delete(f"/api/relations/{sup['id']}").status_code == 409


def test_dashboard_figures(setup):
    c, rel, sup, acc = setup
    from tests.test_invoices import finalize, line, make_invoice
    finalize(c, make_invoice(c, rel, [line()]))  # 200.00 revenue
    book(c, purchase(c, sup, acc))                # 100.00 costs
    d = c.get("/api/reports/dashboard").json()
    assert d["revenue_year"] == "200.00" and d["costs_year"] == "100.00" and d["result_year"] == "100.00"
    assert d["receivables"] == "242.00" and d["payables"] == "121.00" and d["vat_balance"] == "21.00"
    assert len(d["months"]) == 12 and all(isinstance(m["revenue"], str) for m in d["months"])
