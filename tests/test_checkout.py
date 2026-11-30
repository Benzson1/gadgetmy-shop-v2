from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select

from app.models import Order, Product, StockMovement


@pytest.fixture
def products(client, auth_headers):
    """Two products: A (RM 1,299.00, stock 5) and B (RM 99.90, stock 2)."""
    a = {"sku": "A", "name": "Phone A", "price_sen": 129900, "stock": 5}
    b = {"sku": "B", "name": "Case B", "price_sen": 9990, "stock": 2}
    return [client.post("/api/products", json=p, headers=auth_headers).json()["id"] for p in (a, b)]


def order(client, items, email="buyer@example.com", **extra):
    return client.post("/api/orders", json={"email": email, "items": items, **extra})


def stock(db, pid):
    db.expire_all()
    return db.get(Product, pid).stock


def order_count(db):
    return db.scalar(select(func.count()).select_from(Order))


def test_happy_path(client, db, products):
    a, b = products
    r = order(client, [{"product_id": a, "quantity": 2}, {"product_id": b, "quantity": 1}])
    assert r.status_code == 201
    o = r.json()
    assert o["status"] == "pending"
    assert o["total_sen"] == 2 * 129900 + 9990
    assert [i["product_name"] for i in o["items"]] == ["Phone A", "Case B"]
    assert stock(db, a) == 3 and stock(db, b) == 1


def test_invalid_email_422(client, products):
    assert order(client, [{"product_id": products[0], "quantity": 1}], email="bad-email").status_code == 422


@pytest.mark.parametrize("qty", [0, 11, 1.5])
def test_quantity_1_to_10(client, products, qty):
    assert order(client, [{"product_id": products[0], "quantity": qty}]).status_code == 422


def test_max_20_items_per_order(client, auth_headers):
    ids = [
        client.post(
            "/api/products",
            json={"sku": f"P{n}", "name": f"P{n}", "price_sen": 100, "stock": 50},
            headers=auth_headers,
        ).json()["id"]
        for n in range(3)
    ]
    items = [{"product_id": pid, "quantity": 10} for pid in ids]
    assert order(client, items).status_code == 422
    assert order(client, items[:2]).status_code == 201  # exactly 20 is allowed


def test_empty_cart_422(client):
    assert order(client, []).status_code == 422


def test_duplicate_product_line_400(client, products):
    a = products[0]
    r = order(client, [{"product_id": a, "quantity": 1}, {"product_id": a, "quantity": 1}])
    assert r.status_code == 400


def test_unknown_product_404(client, products):
    assert order(client, [{"product_id": 9999, "quantity": 1}]).status_code == 404


def test_inactive_product_409(client, auth_headers, products):
    a = products[0]
    client.post(f"/api/products/{a}/deactivate", headers=auth_headers)
    assert order(client, [{"product_id": a, "quantity": 1}]).status_code == 409


def test_not_enough_stock_409(client, db, products):
    b = products[1]
    r = order(client, [{"product_id": b, "quantity": 3}])
    assert r.status_code == 409
    assert "Case B" in r.json()["detail"]
    assert stock(db, b) == 2 and order_count(db) == 0


def test_all_or_nothing(client, db, products):
    a, b = products
    # A (id lower) is decremented first, then B fails -> A must be rolled back.
    r = order(client, [{"product_id": a, "quantity": 2}, {"product_id": b, "quantity": 3}])
    assert r.status_code == 409
    assert stock(db, a) == 5 and stock(db, b) == 2
    assert order_count(db) == 0
    assert db.scalar(select(func.count()).where(StockMovement.order_id.is_not(None))) == 0


def test_client_price_ignored(client, products):
    a = products[0]
    r = order(client, [{"product_id": a, "quantity": 1, "price_sen": 1}], price_sen=1, total_sen=1)
    assert r.status_code == 201 and r.json()["total_sen"] == 129900


def test_stock_movement_per_item(client, db, products):
    a, b = products
    oid = order(client, [{"product_id": a, "quantity": 2}, {"product_id": b, "quantity": 1}]).json()["id"]
    moves = db.scalars(select(StockMovement).where(StockMovement.order_id == oid)).all()
    assert sorted((m.product_id, m.delta) for m in moves) == [(a, -2), (b, -1)]
    assert all(m.reason == f"order #{oid}" for m in moves)


def test_concurrent_last_unit(client, auth_headers, db):
    pid = client.post(
        "/api/products",
        json={"sku": "LAST", "name": "Last One", "price_sen": 100, "stock": 1},
        headers=auth_headers,
    ).json()["id"]

    def buy(n):
        return order(client, [{"product_id": pid, "quantity": 1}], email=f"b{n}@example.com").status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(buy, range(8)))

    assert codes.count(201) == 1
    assert codes.count(409) == 7
    assert stock(db, pid) == 0
