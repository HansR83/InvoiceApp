import pytest

from app.models.user import Role

ITEM = {"sku": "ADV-UUR", "name": "Advies per uur", "unit": "uur", "sales_price": "95.00", "purchase_price": "0",
        "vat_code": "HOOG"}


def test_item_crud_and_search(admin_client):
    r = admin_client.post("/api/items", json=ITEM)
    assert r.status_code == 201
    admin_client.post("/api/items", json={**ITEM, "sku": "BOEK", "name": "Adviesboek", "vat_code": "LAAG"})
    assert admin_client.post("/api/items", json=ITEM).status_code == 409
    assert admin_client.post("/api/items", json={**ITEM, "sku": "X", "vat_code": "NOPE"}).status_code == 422
    assert admin_client.post("/api/items", json={**ITEM, "sku": "Y", "sales_price": "1.234"}).status_code == 422
    found = admin_client.get("/api/items/search", params={"q": "adv"}).json()
    assert [i["sku"] for i in found][0] == "ADV-UUR"  # code prefix first
    item = r.json()
    upd = admin_client.put(f"/api/items/{item['id']}", json={**ITEM, "sales_price": "99.50"}).json()
    assert upd["sales_price"] == "99.50"


def test_revenue_account_must_be_revenue(admin_client):
    accs = admin_client.get("/api/ledger-accounts").json()
    bank = next(a for a in accs if a["system_role"] == "bank")
    rev = next(a for a in accs if a["system_role"] == "revenue_high")
    assert admin_client.post("/api/items", json={**ITEM, "revenue_account_id": bank["id"]}).status_code == 422
    assert admin_client.post("/api/items", json={**ITEM, "revenue_account_id": rev["id"]}).status_code == 201


def test_stock_correction(admin_client):
    item = admin_client.post("/api/items", json={**ITEM, "track_stock": True, "low_stock_threshold": "2"}).json()
    assert admin_client.post(f"/api/items/{item['id']}/stock", json={"quantity": "3", "reason": "x"}).status_code == 422
    r = admin_client.post(f"/api/items/{item['id']}/stock", json={"quantity": "1.5", "reason": "Telling"}).json()
    assert r["stock_quantity"] == "1.500" and r["low_stock"]
    assert admin_client.get("/api/items", params={"low_stock": True}).json()["total"] == 1


@pytest.mark.parametrize("role,status", [(Role.MEDEWERKER, 201), (Role.ALLEEN_LEZEN, 403)])
def test_item_permissions(role_client, role, status):
    assert role_client(role).post("/api/items", json=ITEM).status_code == status
