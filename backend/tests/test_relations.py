import json

import pytest

from app.models.user import Role
from app.services import relations as svc

ACME = {
    "code": "K001", "name": "Acme BV", "is_company": True, "is_customer": True, "is_supplier": False,
    "customer_type": "nl", "email": "info@acme.nl", "phone": "010-1234567", "kvk_number": "87654321",
    "vat_number": "NL123456789B01", "country": "NL", "payment_term_days": 14, "iban": "NL91ABNA0417164300",
    "tags": ["Groothandel", "vip", "VIP"], "notes": "Goede klant",
    "addresses": [{"kind": "billing", "street": "Coolsingel 1", "postal_code": "3011ad", "city": "Rotterdam", "country": "NL"}],
    "contacts": [{"name": "Jan Jansen", "function": "Inkoop", "email": "jan@acme.nl", "phone": ""}],
}
PERSON = {"name": "Piet Particulier", "is_company": False, "customer_type": "private", "email": "piet@example.nl",
          "country": "NL", "addresses": [{"kind": "billing", "street": "Dorpsstraat 2", "postal_code": "1234AB",
                                          "city": "Ergens", "country": "NL"}]}
DE_CO = {"name": "Muster GmbH", "customer_type": "eu_business", "country": "DE", "vat_number": "DE123456789",
         "addresses": [{"kind": "billing", "street": "Hauptstr. 1", "postal_code": "10115", "city": "Berlin", "country": "DE"}]}


@pytest.fixture
def acme(admin_client):
    r = admin_client.post("/api/relations", json=ACME)
    assert r.status_code == 201, r.text
    return r.json()


def test_create_and_read(admin_client, acme):
    assert acme["tags"] == ["groothandel", "vip"]
    assert acme["addresses"][0]["postal_code"] == "3011 AD"
    assert acme["contacts"][0]["name"] == "Jan Jansen"
    assert acme["city"] == "Rotterdam"
    assert admin_client.get(f"/api/relations/{acme['id']}").json()["name"] == "Acme BV"


def test_duplicate_code(admin_client, acme):
    assert admin_client.post("/api/relations", json=ACME).status_code == 409


@pytest.mark.parametrize("patch", [
    {"is_customer": False, "is_supplier": False},
    {"customer_type": "eu_business"},                 # EU business with NL country
    {"vat_number": "NL123"},
    {"iban": "NL91ABNA0417164301"},
])
def test_relation_validation(admin_client, patch):
    assert admin_client.post("/api/relations", json={**ACME, **patch}).status_code == 422


def test_update_replaces_children_and_audits(admin_client, acme):
    body = {**ACME, "contacts": [], "addresses": [{"kind": "delivery", "city": "Delft", "country": "NL"}]}
    r = admin_client.put(f"/api/relations/{acme['id']}", json=body).json()
    assert r["contacts"] == [] and r["addresses"][0]["kind"] == "delivery"
    log = admin_client.get("/api/audit-log", params={"entity_type": "relation", "action": "update"}).json()
    assert log["total"] == 1 and "contacts" in log["items"][0]["new_value"]


def test_search_and_filters(admin_client, acme):
    admin_client.post("/api/relations", json=PERSON)
    admin_client.post("/api/relations", json={**DE_CO, "is_customer": False, "is_supplier": True})
    names = lambda **p: [r["name"] for r in admin_client.get("/api/relations", params=p).json()["items"]]  # noqa: E731
    assert names(q="acm") == ["Acme BV"]
    assert names(q="87654321") == ["Acme BV"]
    assert names(role="supplier") == ["Muster GmbH"]
    assert names(tag="vip") == ["Acme BV"]
    assert names(country="DE") == ["Muster GmbH"]
    assert names(customer_type="private") == ["Piet Particulier"]
    assert admin_client.get("/api/relations/tags").json() == ["groothandel", "vip"]


@pytest.mark.parametrize("role,read,write,avg", [
    (Role.MEDEWERKER, 200, 201, 403), (Role.ALLEEN_LEZEN, 200, 403, 403), (Role.BOEKHOUDER, 200, 201, 200),
])
def test_relation_permissions(role_client, role, read, write, avg):
    c = role_client(role)
    assert c.get("/api/relations").status_code == read
    r = c.post("/api/relations", json=PERSON)
    assert r.status_code == write
    if write == 201:
        assert c.get(f"/api/relations/{r.json()['id']}/gdpr-export").status_code == avg


def test_access_to_person_is_logged(admin_client):
    p = admin_client.post("/api/relations", json=PERSON).json()
    admin_client.get(f"/api/relations/{p['id']}")
    log = admin_client.get("/api/audit-log", params={"entity_type": "relation", "action": "view"}).json()
    assert log["total"] == 1


def test_timeline_activities(admin_client, acme):
    r = admin_client.post(f"/api/relations/{acme['id']}/activities",
                          json={"kind": "call", "subject": "Offerte besproken", "body": "Belt terug"})
    assert r.status_code == 201
    admin_client.post(f"/api/relations/{acme['id']}/activities", json={"kind": "note", "body": "Let op"})
    assert admin_client.post(f"/api/relations/{acme['id']}/activities", json={"kind": "note"}).status_code == 422
    tl = admin_client.get(f"/api/relations/{acme['id']}/timeline").json()
    assert [i["type"] for i in tl["items"]] == ["note", "call"]
    assert tl["balance"]["receivable_open"] == "0.00"
    assert admin_client.delete(f"/api/relations/{acme['id']}/activities/{r.json()['id']}").status_code == 200


def test_gdpr_export_contains_everything(admin_client, acme):
    admin_client.post(f"/api/relations/{acme['id']}/activities", json={"kind": "email", "subject": "Mail"})
    r = admin_client.get(f"/api/relations/{acme['id']}/gdpr-export")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = json.loads(r.content)
    assert data["email"] == "info@acme.nl" and data["contacts"][0]["email"] == "jan@acme.nl"
    assert data["activities"][0]["subject"] == "Mail"


def test_anonymize(admin_client):
    p = admin_client.post("/api/relations", json={**PERSON, "notes": "Allergisch voor noten"}).json()
    admin_client.post(f"/api/relations/{p['id']}/activities", json={"kind": "call", "subject": "Privézaak"})
    r = admin_client.post(f"/api/relations/{p['id']}/anonymize")
    assert r.status_code == 200
    a = r.json()
    assert a["name"].startswith("Geanonimiseerde relatie") and a["email"] == "" and a["notes"] == ""
    assert a["addresses"][0]["street"] == "" and a["addresses"][0]["country"] == "NL"
    assert a["anonymized_at"] and not a["is_active"]
    tl = admin_client.get(f"/api/relations/{p['id']}/timeline").json()
    assert tl["items"][0]["title"] == "Geanonimiseerd"
    assert admin_client.put(f"/api/relations/{p['id']}", json=PERSON).status_code == 409
    log = admin_client.get("/api/audit-log", params={"action": "anonymize"}).json()["items"][0]
    assert "Piet" not in json.dumps(log)


def test_delete_allowed_without_financial_records(admin_client, acme):
    assert admin_client.delete(f"/api/relations/{acme['id']}").status_code == 200
    assert admin_client.get(f"/api/relations/{acme['id']}").status_code == 404


def test_delete_blocked_with_financial_records(admin_client, acme, monkeypatch):
    monkeypatch.setattr(svc, "FINANCIAL_LINK_CHECKS", [lambda db, rid: rid == acme["id"]])
    r = admin_client.delete(f"/api/relations/{acme['id']}")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "bewaarplicht"
    assert admin_client.get(f"/api/relations/{acme['id']}").json()["has_financial_records"]


def test_csv_roundtrip(admin_client, acme):
    admin_client.post("/api/relations", json=DE_CO)
    csv_text = admin_client.get("/api/relations/export.csv").content.decode("utf-8")
    assert csv_text.startswith("﻿code;naam;")
    assert "Acme BV" in csv_text and "eu_bedrijf" in csv_text
    # change a field and re-import: matched on code, so it updates
    changed = csv_text.replace("Goede klant", "Topklant")
    r = admin_client.post("/api/relations/import", params={"dry_run": True},
                          files={"file": ("r.csv", changed.encode(), "text/csv")}).json()
    assert r["dry_run"] and r["updated"] == 1 and r["created"] == 1 and not r["errors"]
    assert admin_client.get(f"/api/relations/{acme['id']}").json()["notes"] == "Goede klant"  # dry run: no change
    r = admin_client.post("/api/relations/import", params={"dry_run": False},
                          files={"file": ("r.csv", changed.encode(), "text/csv")}).json()
    assert not r["dry_run"] and r["updated"] == 1
    assert admin_client.get(f"/api/relations/{acme['id']}").json()["notes"] == "Topklant"


def test_csv_import_errors_are_all_or_nothing(admin_client):
    text = ("naam;land;klanttype;btw_nummer;iban\n"
            "Goed BV;NL;nl;;\n"
            ";NL;nl;;\n"                      # missing name
            "Fout BV;NL;nl;NL1;\n"            # bad VAT ID
            "Raar BV;NL;onzin;;\n")
    r = admin_client.post("/api/relations/import", params={"dry_run": False},
                          files={"file": ("r.csv", text.encode(), "text/csv")}).json()
    assert r["dry_run"] and r["created"] == 0
    assert [e["row"] for e in r["errors"]] == [3, 4, 5]
    assert admin_client.get("/api/relations", params={"q": "Goed"}).json()["total"] == 0


def test_vies_check(admin_client, monkeypatch):
    rel = admin_client.post("/api/relations", json=DE_CO).json()

    class Resp:
        def raise_for_status(self): pass
        def json(self): return {"isValid": True, "name": "MUSTER GMBH", "address": "BERLIN", "userError": "VALID"}

    calls = []
    monkeypatch.setattr("app.services.vies.httpx.get", lambda url, timeout: calls.append(url) or Resp())
    r = admin_client.post(f"/api/relations/{rel['id']}/vies-check").json()
    assert r["vies_valid"] is True and r["vies_name"] == "MUSTER GMBH" and r["vies_checked_at"]
    assert calls[0].endswith("/ms/DE/vat/123456789")
    # changing the VAT ID clears the old check
    r = admin_client.put(f"/api/relations/{rel['id']}", json={**DE_CO, "vat_number": "DE999999999"}).json()
    assert r["vies_valid"] is None


def test_vies_unavailable(admin_client, monkeypatch):
    import httpx
    rel = admin_client.post("/api/relations", json=DE_CO).json()

    def boom(url, timeout):
        raise httpx.ConnectError("down")

    monkeypatch.setattr("app.services.vies.httpx.get", boom)
    r = admin_client.post(f"/api/relations/{rel['id']}/vies-check")
    assert r.status_code == 502 and "niet bereikbaar" in r.json()["detail"]["message"]
