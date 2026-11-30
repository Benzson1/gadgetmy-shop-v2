from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import Order, Product, StockMovement
from app.routers.dashboard import today_range_utc


@pytest.fixture
def pid(client, auth_headers):
    body = {"sku": "A", "name": "Phone A", "price_sen": 1000, "stock": 10, "low_stock_threshold": 2}
    return client.post("/api/products", json=body, headers=auth_headers).json()["id"]


@pytest.fixture
def oid(client, pid):
    r = client.post(
        "/api/orders", json={"email": "b@example.com", "items": [{"product_id": pid, "quantity": 2}]}
    )
    return r.json()["id"]


def set_status(client, h, oid, s):
    return client.post(f"/api/orders/{oid}/status", json={"status": s}, headers=h)


def cancel(client, h, oid):
    return client.post(f"/api/orders/{oid}/cancel", headers=h)


def stock(db, pid):
    db.expire_all()
    return db.get(Product, pid).stock


# ---------- status flow ----------
def test_pending_to_paid_to_shipped(client, auth_headers, oid):
    assert set_status(client, auth_headers, oid, "paid").json()["status"] == "paid"
    assert set_status(client, auth_headers, oid, "shipped").json()["status"] == "shipped"


def test_cannot_skip_step(client, auth_headers, oid):
    assert set_status(client, auth_headers, oid, "shipped").status_code == 409


def test_cannot_go_backwards(client, auth_headers, oid):
    set_status(client, auth_headers, oid, "paid")
    set_status(client, auth_headers, oid, "shipped")
    assert set_status(client, auth_headers, oid, "paid").status_code == 409


def test_cannot_pay_twice(client, auth_headers, oid):
    set_status(client, auth_headers, oid, "paid")
    assert set_status(client, auth_headers, oid, "paid").status_code == 409


@pytest.mark.parametrize("s", ["done", "cancelled", "pending"])
def test_unknown_or_disallowed_status_422(client, auth_headers, oid, s):
    assert set_status(client, auth_headers, oid, s).status_code == 422


def test_status_missing_order_404(client, auth_headers):
    assert set_status(client, auth_headers, 9999, "paid").status_code == 404


def test_status_requires_login(client, oid):
    assert set_status(client, {}, oid, "paid").status_code == 401


# ---------- cancel ----------
def test_cancel_pending_restores_stock(client, auth_headers, db, pid, oid):
    assert stock(db, pid) == 8
    r = cancel(client, auth_headers, oid)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert stock(db, pid) == 10
    m = db.scalars(select(StockMovement).where(StockMovement.reason == f"cancel order #{oid}")).all()
    assert len(m) == 1 and m[0].delta == 2


def test_cancel_paid_restores_stock(client, auth_headers, db, pid, oid):
    set_status(client, auth_headers, oid, "paid")
    assert cancel(client, auth_headers, oid).status_code == 200
    assert stock(db, pid) == 10


def test_cannot_cancel_shipped(client, auth_headers, db, pid, oid):
    set_status(client, auth_headers, oid, "paid")
    set_status(client, auth_headers, oid, "shipped")
    assert cancel(client, auth_headers, oid).status_code == 409
    assert stock(db, pid) == 8


def test_cancel_twice_restores_once(client, auth_headers, db, pid, oid):
    assert cancel(client, auth_headers, oid).status_code == 200
    assert cancel(client, auth_headers, oid).status_code == 409
    assert stock(db, pid) == 10


def test_cancelled_cannot_be_paid(client, auth_headers, oid):
    cancel(client, auth_headers, oid)
    assert set_status(client, auth_headers, oid, "paid").status_code == 409


def test_cancel_missing_order_404(client, auth_headers):
    assert cancel(client, auth_headers, 9999).status_code == 404


def test_cancel_requires_login(client, oid):
    assert cancel(client, {}, oid).status_code == 401


# ---------- list / detail ----------
def test_list_and_filter(client, auth_headers, oid):
    assert [o["id"] for o in client.get("/api/orders", headers=auth_headers).json()] == [oid]
    r = client.get("/api/orders", params={"status": "paid"}, headers=auth_headers)
    assert r.json() == []


def test_list_requires_login(client):
    assert client.get("/api/orders").status_code == 401


def test_get_missing_order_404(client, auth_headers):
    assert client.get("/api/orders/9999", headers=auth_headers).status_code == 404


def test_price_change_does_not_affect_old_order(client, auth_headers, pid, oid):
    client.patch(f"/api/products/{pid}", json={"price_sen": 1}, headers=auth_headers)
    o = client.get(f"/api/orders/{oid}", headers=auth_headers).json()
    assert o["items"][0]["unit_price_sen"] == 1000 and o["total_sen"] == 2000


# ---------- dashboard ----------
def test_dashboard(client, auth_headers, pid):
    def buy(q):
        return client.post(
            "/api/orders", json={"email": "b@example.com", "items": [{"product_id": pid, "quantity": q}]}
        ).json()["id"]

    buy(2)
    cancel(client, auth_headers, buy(3))
    d = client.get("/api/dashboard", headers=auth_headers).json()
    assert d["orders_today"] == 2
    assert d["revenue_today_sen"] == 2000  # cancelled order excluded


def test_dashboard_excludes_yesterday(client, auth_headers, db, oid):
    db.get(Order, oid).created_at = datetime.now(timezone.utc) - timedelta(days=2)
    db.commit()
    d = client.get("/api/dashboard", headers=auth_headers).json()
    assert d["orders_today"] == 0 and d["revenue_today_sen"] == 0


def test_dashboard_low_stock(client, auth_headers):
    def make(sku, stock, threshold):
        body = {"sku": sku, "name": sku, "price_sen": 100, "stock": stock, "low_stock_threshold": threshold}
        return client.post("/api/products", json=body, headers=auth_headers).json()["id"]

    make("LOW", 3, 5)
    make("EQUAL", 5, 5)
    make("OK", 6, 5)
    off = make("OFF", 0, 5)
    client.post(f"/api/products/{off}/deactivate", headers=auth_headers)
    assert client.get("/api/dashboard", headers=auth_headers).json()["low_stock_count"] == 2


def test_dashboard_requires_login(client):
    assert client.get("/api/dashboard").status_code == 401


def test_today_uses_malaysia_time():
    # 15:30 UTC on 1 Dec = 23:30 in Malaysia -> still 1 Dec.
    now = datetime(2026, 12, 1, 15, 30, tzinfo=timezone.utc)
    start, end = today_range_utc(now)
    assert start == datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc)
    # 16:30 UTC on 1 Dec = 00:30 on 2 Dec in Malaysia -> new day.
    start, _ = today_range_utc(datetime(2026, 12, 1, 16, 30, tzinfo=timezone.utc))
    assert start == datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc)
