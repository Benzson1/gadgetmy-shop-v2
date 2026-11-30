import pytest
from sqlalchemy import select

from app.models import StockMovement


def make(client, headers, **overrides):
    body = {"sku": "IP15-128", "name": "iPhone 15 128GB", "price_sen": 129900, "stock": 5}
    body.update(overrides)
    return client.post("/api/products", json=body, headers=headers)


def test_create_ok(client, auth_headers, db):
    r = make(client, auth_headers)
    assert r.status_code == 201
    p = r.json()
    assert p["price_sen"] == 129900 and p["stock"] == 5 and p["is_active"] is True
    moves = db.scalars(select(StockMovement)).all()
    assert len(moves) == 1 and moves[0].delta == 5 and moves[0].reason == "initial stock"


@pytest.mark.parametrize("price", [0, -1])
def test_price_must_be_positive(client, auth_headers, price):
    assert make(client, auth_headers, price_sen=price).status_code == 422


@pytest.mark.parametrize("price", [12.5, "1250"])
def test_price_must_be_integer(client, auth_headers, price):
    assert make(client, auth_headers, price_sen=price).status_code == 422


def test_stock_not_negative(client, auth_headers):
    assert make(client, auth_headers, stock=-1).status_code == 422


def test_threshold_not_negative(client, auth_headers):
    assert make(client, auth_headers, low_stock_threshold=-1).status_code == 422


def test_blank_name_422(client, auth_headers):
    assert make(client, auth_headers, name="   ").status_code == 422


def test_duplicate_sku_409(client, auth_headers):
    make(client, auth_headers)
    assert make(client, auth_headers, sku="ip15-128").status_code == 409  # case-insensitive


def test_create_requires_login(client):
    assert make(client, {}).status_code == 401


def test_edit(client, auth_headers):
    pid = make(client, auth_headers).json()["id"]
    r = client.patch(f"/api/products/{pid}", json={"price_sen": 119900}, headers=auth_headers)
    assert r.status_code == 200 and r.json()["price_sen"] == 119900


def test_edit_cannot_change_stock(client, auth_headers):
    pid = make(client, auth_headers).json()["id"]
    r = client.patch(f"/api/products/{pid}", json={"stock": 999}, headers=auth_headers)
    assert r.status_code == 422


def test_edit_missing_product_404(client, auth_headers):
    r = client.patch("/api/products/9999", json={"name": "x"}, headers=auth_headers)
    assert r.status_code == 404


def test_edit_requires_login(client, auth_headers):
    pid = make(client, auth_headers).json()["id"]
    assert client.patch(f"/api/products/{pid}", json={"name": "x"}).status_code == 401


def test_deactivate_hides_from_public(client, auth_headers):
    pid = make(client, auth_headers).json()["id"]
    r = client.post(f"/api/products/{pid}/deactivate", headers=auth_headers)
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert client.get("/api/products").json() == []
    assert client.get(f"/api/products/{pid}").status_code == 404
    # still in DB, visible to staff
    assert len(client.get("/api/admin/products", headers=auth_headers).json()) == 1


def test_admin_list_requires_login(client):
    assert client.get("/api/admin/products").status_code == 401


def test_search(client, auth_headers):
    make(client, auth_headers)
    make(client, auth_headers, sku="GPX-9", name="Google Pixel 9")
    names = [p["name"] for p in client.get("/api/products", params={"q": "iphone"}).json()]
    assert names == ["iPhone 15 128GB"]
    skus = [p["sku"] for p in client.get("/api/products", params={"q": "gpx"}).json()]
    assert skus == ["GPX-9"]


def test_search_wildcard_is_literal(client, auth_headers):
    make(client, auth_headers)
    assert client.get("/api/products", params={"q": "%"}).json() == []


def test_low_stock_flag(client, auth_headers):
    p = make(client, auth_headers, stock=3, low_stock_threshold=5).json()
    assert p["is_low_stock"] is True
    p = make(client, auth_headers, sku="X2", stock=6, low_stock_threshold=5).json()
    assert p["is_low_stock"] is False


def test_public_hides_internal_fields(client, auth_headers):
    make(client, auth_headers)
    p = client.get("/api/products").json()[0]
    assert "low_stock_threshold" not in p and "is_active" not in p
