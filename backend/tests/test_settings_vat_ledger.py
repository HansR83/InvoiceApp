import pytest

from app.models.user import Role

VALID_COMPANY = {
    "name": "Demo BV", "legal_form": "bv", "street": "Damrak 1", "postal_code": "1012lg", "city": "Amsterdam",
    "country": "NL", "kvk_number": "12345678", "vat_number": "NL123456789B01", "iban": "NL91ABNA0417164300",
    "bic": "ABNANL2A", "email": "info@demo.nl", "phone": "020-1234567", "website": "",
    "default_payment_term_days": 14, "invoice_number_format": "{YYYY}-{0000}",
    "credit_number_format": "C{YYYY}-{0000}", "kor_enabled": False, "kor_text": "KOR",
    "invoice_footer": "Bedankt!", "terms_and_conditions": "",
}

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_company_defaults_and_missing_fields(admin_client):
    r = admin_client.get("/api/settings/company").json()
    assert r["default_payment_term_days"] == 30
    assert r["invoice_number_format"] == "{YYYY}-{0000}"
    assert "KvK-nummer" in r["missing_for_invoicing"]


def test_update_company(admin_client):
    r = admin_client.put("/api/settings/company", json=VALID_COMPANY)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["postal_code"] == "1012 LG" and body["missing_for_invoicing"] == []
    audit = admin_client.get("/api/audit-log", params={"entity_type": "company_settings"}).json()
    assert audit["total"] == 1


@pytest.mark.parametrize("field,value", [
    ("kvk_number", "123"), ("vat_number", "NL1"), ("iban", "NL00BANK0123456789"),
    ("invoice_number_format", "{YYYY}"), ("postal_code", "abc"),
])
def test_company_validation(admin_client, field, value):
    r = admin_client.put("/api/settings/company", json={**VALID_COMPANY, field: value})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "validation_error"


def test_company_write_admin_only(role_client):
    c = role_client(Role.BOEKHOUDER)
    assert c.get("/api/settings/company").status_code == 200
    assert c.put("/api/settings/company", json=VALID_COMPANY).status_code == 403


def test_number_preview(admin_client):
    r = admin_client.get("/api/settings/number-preview", params={"fmt": "F{YY}-{000}"})
    assert r.status_code == 200 and r.json()["examples"][0].endswith("-001")


def test_logo_upload(admin_client):
    r = admin_client.post("/api/settings/company/logo", files={"file": ("logo.png", PNG, "image/png")})
    assert r.status_code == 200 and r.json()["has_logo"]
    got = admin_client.get("/api/settings/company/logo")
    assert got.status_code == 200 and got.content == PNG and got.headers["content-type"] == "image/png"
    assert admin_client.delete("/api/settings/company/logo").status_code == 200
    assert admin_client.get("/api/settings/company/logo").status_code == 404


@pytest.mark.parametrize("content,name", [
    (b"<svg onload='alert(1)'></svg>", "logo.svg"),
    (b"MZ\x90\x00", "logo.png"),          # executable renamed to .png
    (b"", "empty.png"),
])
def test_logo_rejects_bad_files(admin_client, content, name):
    r = admin_client.post("/api/settings/company/logo", files={"file": (name, content, "image/png")})
    assert r.status_code in (415, 422)


def test_logo_size_limit(admin_client):
    big = PNG + b"\x00" * (2 * 1024 * 1024)
    assert admin_client.post("/api/settings/company/logo", files={"file": ("l.png", big, "image/png")}).status_code == 413


def test_seeded_vat_rates_by_date(admin_client):
    old = {r["code"]: r for r in admin_client.get("/api/vat-rates", params={"on": "2018-06-01"}).json()}
    new = {r["code"]: r for r in admin_client.get("/api/vat-rates", params={"on": "2026-06-01"}).json()}
    assert old["LAAG"]["percentage"] == "6.00" and new["LAAG"]["percentage"] == "9.00"
    assert new["HOOG"]["percentage"] == "21.00" and new["HOOG"]["sales_rubriek"] == "1a"
    assert new["ICP"]["sales_rubriek"] == "3b" and new["ICP"]["requires_customer_vat_id"]
    assert new["VERLEGD_NL"]["invoice_text"] == "Btw verlegd" and new["VERLEGD_NL"]["purchase_rubriek"] == "2a"
    assert new["EXPORT"]["sales_rubriek"] == "3a"
    assert new["VRIJ"]["sales_rubriek"] is None
    assert set(new) == {"HOOG", "LAAG", "NUL", "VRIJ", "VERLEGD_NL", "ICP", "EXPORT"}


def test_rate_change_by_new_period(admin_client):
    rates = admin_client.get("/api/vat-rates").json()
    hoog = next(r for r in rates if r["code"] == "HOOG")
    payload = {"code": "HOOG", "description": "Btw hoog", "kind": "standard", "percentage": "22.00",
               "valid_from": "2030-01-01", "sales_rubriek": "1a"}
    # overlaps the open-ended current rate
    assert admin_client.post("/api/vat-rates", json=payload).json()["detail"]["code"] == "vat_overlap"
    assert admin_client.patch(f"/api/vat-rates/{hoog['id']}", json={"valid_to": "2029-12-31"}).status_code == 200
    assert admin_client.post("/api/vat-rates", json=payload).status_code == 201
    calc = admin_client.post("/api/vat/calculate", json={"date": "2030-02-01", "lines": [
        {"quantity": "1", "unit_price": "100", "vat_code": "HOOG"}]}).json()
    assert calc["vat"] == "22.00"
    calc = admin_client.post("/api/vat/calculate", json={"date": "2029-02-01", "lines": [
        {"quantity": "1", "unit_price": "100", "vat_code": "HOOG"}]}).json()
    assert calc["vat"] == "21.00"


def test_vat_percentage_not_editable(admin_client):
    rate = admin_client.get("/api/vat-rates").json()[0]
    r = admin_client.patch(f"/api/vat-rates/{rate['id']}", json={"percentage": "1.00"})
    assert r.status_code == 200 and r.json()["percentage"] == rate["percentage"]


def test_vat_rates_admin_only(role_client):
    c = role_client(Role.BOEKHOUDER)
    assert c.post("/api/vat-rates", json={"code": "X", "description": "x", "kind": "zero", "percentage": "0",
                                          "valid_from": "2030-01-01"}).status_code == 403


def test_calculate_endpoint_and_kor(admin_client):
    body = {"date": "2026-03-01", "lines": [
        {"quantity": "1", "unit_price": "0.50", "vat_code": "HOOG"},
        {"quantity": "1", "unit_price": "0.50", "vat_code": "HOOG"},
        {"quantity": "1", "unit_price": "0.50", "vat_code": "HOOG"},
        {"quantity": "2", "unit_price": "10", "vat_code": "LAAG"},
    ]}
    r = admin_client.post("/api/vat/calculate", json=body).json()
    assert r["vat"] == "2.13" and r["net"] == "21.50" and not r["kor"]
    admin_client.put("/api/settings/company", json={**VALID_COMPANY, "kor_enabled": True})
    r = admin_client.post("/api/vat/calculate", json=body).json()
    assert r["vat"] == "0.00" and r["kor"]
    bad = admin_client.post("/api/vat/calculate", json={"date": "2026-03-01", "lines": [
        {"quantity": "1", "unit_price": "1", "vat_code": "NOPE"}]})
    assert bad.status_code == 422


def test_suggest_endpoint(admin_client):
    r = admin_client.post("/api/vat/suggest", json={"customer_type": "eu_business", "item_vat_code": "HOOG",
                                                    "country": "BE", "has_valid_vat_id": True})
    assert r.json()["vat_code"] == "ICP"


def test_chart_of_accounts_seeded(admin_client):
    accs = admin_client.get("/api/ledger-accounts").json()
    roles = {a["system_role"] for a in accs if a["system_role"]}
    for needed in ("debtors", "creditors", "vat_payable_high", "vat_payable_low", "vat_payable_reverse",
                   "vat_receivable", "bank", "cash", "revenue_high", "revenue_low", "revenue_icp", "revenue_export",
                   "equity", "private_withdrawals", "current_result"):
        assert needed in roles
    assert len(accs) >= 60


def test_ledger_add_and_rename(admin_client):
    r = admin_client.post("/api/ledger-accounts", json={"code": "4425", "name": "Hosting", "account_type": "expense",
                                                        "category": "Kantoorkosten"})
    assert r.status_code == 201
    acc = r.json()
    assert admin_client.post("/api/ledger-accounts", json={"code": "4425", "name": "x", "account_type": "expense"}).status_code == 409
    r = admin_client.patch(f"/api/ledger-accounts/{acc['id']}", json={"name": "Hosting en domeinen", "account_type": "revenue"})
    assert r.json()["name"] == "Hosting en domeinen" and r.json()["account_type"] == "expense"


def test_system_account_cannot_be_deactivated(admin_client):
    bank = next(a for a in admin_client.get("/api/ledger-accounts").json() if a["system_role"] == "bank")
    r = admin_client.patch(f"/api/ledger-accounts/{bank['id']}", json={"is_active": False})
    assert r.status_code == 409


@pytest.mark.parametrize("role,status", [(Role.BOEKHOUDER, 201), (Role.MEDEWERKER, 403), (Role.ALLEEN_LEZEN, 403)])
def test_ledger_permissions(role_client, role, status):
    c = role_client(role)
    r = c.post("/api/ledger-accounts", json={"code": "4999", "name": "Test", "account_type": "expense"})
    assert r.status_code == status


def test_custom_validation_message_is_passed_through(admin_client):
    r = admin_client.put("/api/settings/company", json={**VALID_COMPANY, "kvk_number": "123"})
    fields = r.json()["detail"]["fields"]
    assert {"field": "kvk_number", "message": "Een KvK-nummer bestaat uit 8 cijfers."} in fields
