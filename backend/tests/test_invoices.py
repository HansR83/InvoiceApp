from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.nlformat import money, wik_collection_costs
from app.models.user import Role
from tests.conftest import login
from tests.test_settings_vat_ledger import VALID_COMPANY

TODAY = date.today().isoformat()
NL_CUSTOMER = {"code": "K1", "name": "Klant BV", "customer_type": "nl", "country": "NL", "email": "fin@klant.nl",
               "vat_number": "NL123456789B01",
               "addresses": [{"kind": "billing", "street": "Kerkstraat 1", "postal_code": "1234AB", "city": "Utrecht", "country": "NL"}]}
DE_CUSTOMER = {"name": "Kunde GmbH", "customer_type": "eu_business", "country": "DE", "vat_number": "DE123456789",
               "addresses": [{"kind": "billing", "street": "Hauptstr. 1", "postal_code": "10115", "city": "Berlin", "country": "DE"}]}
CONSUMER = {"name": "Piet Prive", "is_company": False, "customer_type": "private", "country": "NL",
            "addresses": [{"kind": "billing", "street": "Laan 2", "postal_code": "1234AB", "city": "Delft", "country": "NL"}]}


def line(desc="Advies", qty="2", price="100.00", vat="HOOG", **kw):
    return {"description": desc, "quantity": qty, "unit": "uur", "unit_price": price, "vat_code": vat, **kw}


@pytest.fixture
def setup(admin_client):
    assert admin_client.put("/api/settings/company", json=VALID_COMPANY).status_code == 200
    rel = admin_client.post("/api/relations", json=NL_CUSTOMER).json()
    return admin_client, rel


def make_invoice(c, rel, lines=None, **kw):
    body = {"relation_id": rel["id"], "invoice_date": TODAY, "lines": lines if lines is not None else [line()], **kw}
    r = c.post("/api/invoices", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def finalize(c, inv):
    r = c.post(f"/api/invoices/{inv['id']}/finalize")
    assert r.status_code == 200, r.text
    return r.json()


def test_concept_totals_and_due_date(setup):
    c, rel = setup
    inv = make_invoice(c, rel, [line(), line("Boek", "1", "20.00", "LAAG")])
    assert inv["status"] == "concept" and inv["number"] is None
    assert (inv["total_net"], inv["total_vat"], inv["total_gross"]) == ("220.00", "43.80", "263.80")
    assert inv["due_date"] == (date.today() + timedelta(days=14)).isoformat()  # company default 14
    assert inv["problems"] == []


def test_relation_payment_term_override(setup):
    c, rel = setup
    c.put(f"/api/relations/{rel['id']}", json={**NL_CUSTOMER, "payment_term_days": 60})
    inv = make_invoice(c, rel)
    assert inv["payment_term_days"] == 60


def test_finalize_assigns_gap_free_numbers(setup):
    c, rel = setup
    a = make_invoice(c, rel)
    b = make_invoice(c, rel)
    concept = make_invoice(c, rel)
    c.delete(f"/api/invoices/{concept['id']}")  # deleting a concept never costs a number
    a, b = finalize(c, a), finalize(c, b)
    year = date.today().year
    assert (a["number"], b["number"]) == (f"{year}-0001", f"{year}-0002")
    assert a["status"] == "final" and a["pdf_document_id"] and a["snapshot"]["seller"]["kvk_number"] == "12345678"


def test_finalize_blocked_with_clear_messages(admin_client):
    rel = admin_client.post("/api/relations", json={**NL_CUSTOMER, "addresses": []}).json()
    inv = make_invoice(admin_client, rel, [line(desc="")])
    r = admin_client.post(f"/api/invoices/{inv['id']}/finalize")
    assert r.status_code == 422
    problems = " ".join(r.json()["detail"]["problems"])
    assert "Instellingen" in problems and "KvK-nummer" in problems
    assert "factuuradres" in problems and "omschrijving" in problems


def test_final_invoice_is_immutable(setup, db):
    c, rel = setup
    inv = finalize(c, make_invoice(c, rel))
    assert c.put(f"/api/invoices/{inv['id']}", json={"relation_id": rel["id"], "invoice_date": TODAY, "lines": []}).status_code == 409
    r = c.delete(f"/api/invoices/{inv['id']}")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "bewaarplicht"
    # and the database refuses it too, whatever the application does
    for sql in (f"UPDATE sales_invoices SET total_gross = 1 WHERE id = {inv['id']}",
                f"DELETE FROM sales_invoices WHERE id = {inv['id']}",
                f"UPDATE sales_invoice_lines SET unit_price = 1 WHERE invoice_id = {inv['id']}",
                f"UPDATE sales_invoices SET status = 'concept' WHERE id = {inv['id']}",
                f"DELETE FROM stored_documents WHERE id = {inv['pdf_document_id']}"):
        with pytest.raises(DBAPIError):
            with db.begin_nested():
                db.execute(text(sql))


def test_medewerker_drafts_but_cannot_finalize(setup, client, make_user):
    c, rel = setup
    make_user("mw@example.nl", Role.MEDEWERKER)
    c.cookies.clear()
    login(client, "mw@example.nl")
    inv = make_invoice(client, rel)
    assert client.post(f"/api/invoices/{inv['id']}/finalize").status_code == 403


def test_readonly_cannot_create(setup, client, make_user):
    _, rel = setup
    make_user("ro@example.nl", Role.ALLEEN_LEZEN)
    client.cookies.clear()
    login(client, "ro@example.nl")
    r = client.post("/api/invoices", json={"relation_id": rel["id"], "invoice_date": TODAY, "lines": []})
    assert r.status_code == 403


def test_icp_requires_eu_vat_id_and_prints_text(setup):
    c, _ = setup
    de = c.post("/api/relations", json=DE_CUSTOMER).json()
    inv = finalize(c, make_invoice(c, de, [line(vat="ICP")]))
    assert inv["total_vat"] == "0.00"
    assert "Intracommunautaire levering, btw verlegd" in inv["vat_texts"]
    assert "vat_number" not in inv["snapshot"]["buyer"]  # the customer's VAT number is not printed (Hans, 2026-12-12)
    nl = c.post("/api/relations", json={**NL_CUSTOMER, "code": "K2"}).json()
    bad = make_invoice(c, nl, [line(vat="ICP")])
    problems = c.post(f"/api/invoices/{bad['id']}/finalize").json()["detail"]["problems"]
    assert any("ander EU-land" in p for p in problems)


def test_customer_vat_id_not_required(setup):
    c, _ = setup
    rel = c.post("/api/relations", json={**NL_CUSTOMER, "code": "K3", "vat_number": ""}).json()
    inv = make_invoice(c, rel, [line(vat="VERLEGD_NL")])
    assert inv["problems"] == []


def test_invoice_in_customer_language(setup, db):
    from app.models.sales import SalesInvoice
    from app.services import documents
    from app.services import sales as svc

    c, _ = setup
    de = c.post("/api/relations", json={**DE_CUSTOMER, "language": "en"}).json()
    assert de["language"] == "en"
    inv = finalize(c, make_invoice(c, de, [line(vat="ICP")]))
    assert inv["snapshot"]["language"] == "en"
    assert inv["vat_texts"] == ["Intra-Community supply, VAT reverse-charged"]
    obj = db.get(SalesInvoice, inv["id"])
    html = documents.render_invoice_html(svc.document_data(db, obj), svc.get_template(db, None))
    assert "Invoice number" in html and "Total due" in html and "Germany" in html and "Netherlands" in html
    assert "DE123456789" not in html and "Factuur" not in html
    assert c.post("/api/relations", json={**NL_CUSTOMER, "code": "K9", "language": "fr"}).status_code == 422


def test_dutch_invoice_shows_both_countries(setup, db):
    from app.models.sales import SalesInvoice
    from app.services import documents
    from app.services import sales as svc

    c, rel = setup
    inv = finalize(c, make_invoice(c, rel))
    html = documents.render_invoice_html(svc.document_data(db, db.get(SalesInvoice, inv["id"])), svc.get_template(db, None))
    assert html.count("Nederland") >= 2 and "NL123456789B01" in html  # seller's own VAT id stays
    assert "Factuurnummer" in html and 'lang="nl"' in html


def test_export_only_outside_eu(setup):
    c, rel = setup
    inv = make_invoice(c, rel, [line(vat="EXPORT")])
    assert any("buiten de EU" in p for p in inv["problems"])


def test_vat_rate_follows_supply_date(setup):
    c, rel = setup
    inv = make_invoice(c, rel, [line(qty="1", price="100", vat="LAAG")], supply_date="2018-12-15")
    assert inv["total_vat"] == "6.00"


def test_kor(setup):
    c, rel = setup
    c.put("/api/settings/company", json={**VALID_COMPANY, "kor_enabled": True, "kor_text": "KOR: geen btw."})
    inv = finalize(c, make_invoice(c, rel))
    assert inv["total_vat"] == "0.00" and inv["kor_applied"]
    assert inv["vat_texts"][0] == "KOR: geen btw."


def test_pdf_concept_and_final(setup):
    c, rel = setup
    inv = make_invoice(c, rel)
    r = c.get(f"/api/invoices/{inv['id']}/pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "concept" in r.headers["content-disposition"]
    inv = finalize(c, inv)
    a = c.get(f"/api/invoices/{inv['id']}/pdf").content
    b = c.get(f"/api/invoices/{inv['id']}/pdf").content
    assert a == b  # the stored, exact version
    doc = c.get(f"/api/documents/{inv['pdf_document_id']}")
    assert doc.content == a and len(doc.headers["x-content-sha256"]) == 64


def test_payments_and_status_flow(setup, db):
    c, rel = setup
    inv = finalize(c, make_invoice(c, rel))   # 242.00
    assert c.post(f"/api/invoices/{inv['id']}/mark-sent").json()["status"] == "sent"
    r = c.post(f"/api/invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "300.00"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "overpayment"
    inv = c.post(f"/api/invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "100.00"}).json()
    assert inv["status"] == "partially_paid" and inv["open_amount"] == "142.00"
    inv = c.post(f"/api/invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "142.00", "method": "cash"}).json()
    assert inv["status"] == "paid" and inv["open_amount"] == "0.00"
    pid = inv["payments"][1]["id"]
    inv = c.post(f"/api/invoices/{inv['id']}/payments/{pid}/reverse").json()
    assert inv["status"] == "partially_paid" and inv["payments"][-1]["amount"] == "-142.00"
    assert c.post(f"/api/invoices/{inv['id']}/payments/{pid}/reverse").status_code == 409
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(text(f"DELETE FROM sales_payments WHERE id = {pid}"))


def test_no_payment_on_concept(setup):
    c, rel = setup
    inv = make_invoice(c, rel)
    assert c.post(f"/api/invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "1"}).status_code == 409


def test_full_credit_note(setup):
    c, rel = setup
    inv = finalize(c, make_invoice(c, rel, [line(), line("Boek", "1", "20.00", "LAAG")]))
    credit = c.post(f"/api/invoices/{inv['id']}/credit").json()
    assert credit["kind"] == "credit" and credit["credited_invoice_id"] == inv["id"]
    assert credit["total_gross"] == "-" + inv["total_gross"] and credit["total_vat"] == "-" + inv["total_vat"]
    credit = finalize(c, credit)
    assert credit["number"] == f"C{date.today().year}-0001"
    assert credit["credited_invoice_number"] == inv["number"]
    assert credit["snapshot"]["credited_number"] == inv["number"]
    orig = c.get(f"/api/invoices/{inv['id']}").json()
    assert orig["status"] == "credited" and orig["open_amount"] == "0.00"
    assert c.post(f"/api/invoices/{inv['id']}/credit").json()["detail"]["code"] == "fully_credited"


def test_partial_credit_and_over_credit(setup):
    c, rel = setup
    inv = finalize(c, make_invoice(c, rel))  # 2 x 100 + 21% = 242
    credit = c.post(f"/api/invoices/{inv['id']}/credit").json()
    body = {"relation_id": rel["id"], "invoice_date": TODAY, "lines": [line(qty="-1")]}
    credit = c.put(f"/api/invoices/{credit['id']}", json=body).json()
    credit = finalize(c, credit)
    orig = c.get(f"/api/invoices/{inv['id']}").json()
    assert orig["status"] == "partially_paid" and orig["open_amount"] == "121.00" and orig["amount_credited"] == "121.00"
    second = c.post(f"/api/invoices/{inv['id']}/credit").json()
    second = c.put(f"/api/invoices/{second['id']}", json={**body, "lines": [line(qty="-2")]}).json()
    assert any("meer dan er nog" in p for p in second["problems"])


def test_credit_after_payment_creates_refund(setup):
    c, rel = setup
    inv = finalize(c, make_invoice(c, rel))
    c.post(f"/api/invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "242.00"})
    finalize(c, c.post(f"/api/invoices/{inv['id']}/credit").json())
    orig = c.get(f"/api/invoices/{inv['id']}").json()
    assert orig["open_amount"] == "-242.00" and orig["status"] == "credited"  # we owe the customer
    r = c.post(f"/api/invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "-250.00"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "bad_refund"
    r = c.post(f"/api/invoices/{inv['id']}/payments", json={"payment_date": TODAY, "amount": "-242.00", "reference": "Terugbetaald"})
    assert r.status_code == 201 and r.json()["open_amount"] == "0.00" and r.json()["status"] == "credited"


def test_stock_moves_on_finalize_and_credit(setup):
    c, rel = setup
    item = c.post("/api/items", json={"sku": "BOEK", "name": "Boek", "sales_price": "20.00", "vat_code": "LAAG",
                                      "track_stock": True, "low_stock_threshold": "5"}).json()
    c.post(f"/api/items/{item['id']}/stock", json={"quantity": "10", "reason": "Beginvoorraad"})
    inv = finalize(c, make_invoice(c, rel, [line("Boek", "6", "20.00", "LAAG", item_id=item["id"])]))
    it = c.get(f"/api/items/{item['id']}").json()
    assert it["stock_quantity"] == "4.000" and it["low_stock"]
    credit = c.post(f"/api/invoices/{inv['id']}/credit").json()
    finalize(c, credit)
    assert c.get(f"/api/items/{item['id']}").json()["stock_quantity"] == "10.000"
    kinds = [m["kind"] for m in c.get(f"/api/items/{item['id']}/stock").json()]
    assert sorted(kinds) == ["correction", "sale", "sale_credit"]


def test_overdue_and_reminders(setup):
    c, rel = setup
    old = (date.today() - timedelta(days=40)).isoformat()
    inv = finalize(c, make_invoice(c, rel, invoice_date=old))
    over = c.get("/api/invoices/overdue").json()
    assert [i["id"] for i in over] == [inv["id"]] and over[0]["overdue"]
    r = c.post(f"/api/invoices/{inv['id']}/reminders", json={"level": 1})
    assert r.status_code == 201
    inv = r.json()
    assert inv["reminder_level"] == 1 and inv["reminders"][0]["document_id"]
    pdf = c.get(f"/api/documents/{inv['reminders'][0]['document_id']}")
    assert pdf.content.startswith(b"%PDF")
    r = c.post(f"/api/invoices/{inv['id']}/reminders", json={"level": 2, "send_email": True})
    assert r.status_code == 503  # SMTP not configured


def test_email_invoice(setup, monkeypatch):
    c, rel = setup
    sent = {}
    monkeypatch.setattr("app.routers.invoices.send_mail",
                        lambda to, subject, body, attachments=None: sent.update(to=to, subject=subject, att=attachments))
    inv = finalize(c, make_invoice(c, rel))
    r = c.post(f"/api/invoices/{inv['id']}/email", json={})
    assert r.status_code == 200 and r.json()["status"] == "sent"
    assert sent["to"] == "fin@klant.nl" and inv["number"] in sent["subject"]
    assert sent["att"][0][1].startswith(b"%PDF")


def test_relation_with_invoice_cannot_be_deleted(setup):
    c, rel = setup
    finalize(c, make_invoice(c, rel))
    assert c.delete(f"/api/relations/{rel['id']}").json()["detail"]["code"] == "bewaarplicht"
    tl = c.get(f"/api/relations/{rel['id']}/timeline").json()
    assert tl["balance"]["receivable_open"] == "242.00"
    assert tl["items"][0]["type"] == "invoice"


def test_wik_costs():
    assert wik_collection_costs(D("100")) == D("40.00")       # minimum
    assert wik_collection_costs(D("1000")) == D("150.00")
    assert wik_collection_costs(D("5000")) == D("625.00")     # 375 + 250
    assert wik_collection_costs(D("10_000_000")) == D("6775.00")


def test_money_format():
    assert money(D("1234.5")) == "€ 1.234,50"
    assert money(D("-0.5")) == "€ -0,50"
    assert money(D("1234567.891")) == "€ 1.234.567,89"


def test_template_preview_and_default(admin_client):
    tpls = admin_client.get("/api/invoice-templates").json()
    assert tpls[0]["is_default"]
    body = {"name": "Blauw", "is_default": True, "primary_color": "#0055aa", "font_family": "Serif", "show_logo": False,
            "header_text": "Kop", "footer_text": "Voet", "options": {"show_sku": True, "bogus": True}}
    r = admin_client.post("/api/invoice-templates/preview", json=body)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    new = admin_client.post("/api/invoice-templates", json=body).json()
    assert new["options"] == {"show_sku": True}
    tpls = {t["name"]: t for t in admin_client.get("/api/invoice-templates").json()}
    assert tpls["Blauw"]["is_default"] and not tpls["Standaard"]["is_default"]
    r = admin_client.put(f"/api/invoice-templates/{new['id']}", json={**body, "is_default": False})
    assert r.json()["detail"]["code"] == "need_default"
    assert admin_client.post("/api/invoice-templates", json={**body, "name": "X", "primary_color": "blue"}).status_code == 422


def test_reminder_template_validation(admin_client):
    r = admin_client.put("/api/reminder-templates/1", json={"name": "H", "subject": "{{ number", "body": "x", "days_after_due": 7})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "template_error"
    r = admin_client.put("/api/reminder-templates/1", json={"name": "H", "subject": "Herinnering {{ number }}",
                                                            "body": "Open: {{ open_amount }}", "days_after_due": 7})
    assert r.status_code == 200


def test_reminder_template_is_sandboxed(admin_client):
    r = admin_client.put("/api/reminder-templates/1", json={"name": "H", "subject": "x",
                                                            "body": "{{ ''.__class__.__mro__[1].__subclasses__() }}",
                                                            "days_after_due": 7})
    assert r.status_code == 422
