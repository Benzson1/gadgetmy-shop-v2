"""Fixes from the security review (issue #15)."""

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app import ratelimit
from app.auth import verify_password
from app.models import Staff
from app.ratelimit import login_limiter, order_limiter
from tests.conftest import STAFF_EMAIL, STAFF_PASSWORD


@pytest.fixture
def limits_on():
    for limiter in (login_limiter, order_limiter):
        limiter.enabled = True


def login(client, password="wrong"):
    return client.post("/api/auth/login", json={"email": STAFF_EMAIL, "password": password})


def test_login_rate_limited(client, staff, limits_on):
    codes = [login(client).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
    r = login(client, STAFF_PASSWORD)  # even the right password is blocked for now
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


def test_order_rate_limited(client, auth_headers, limits_on):
    body = {"sku": "A", "name": "A", "price_sen": 100, "stock": 100}
    pid = client.post("/api/products", json=body, headers=auth_headers).json()["id"]
    order = {"email": "b@example.com", "items": [{"product_id": pid, "quantity": 1}]}
    codes = [client.post("/api/orders", json=order).status_code for _ in range(11)]
    assert codes == [201] * 10 + [429]


def test_limits_are_per_ip(monkeypatch, limits_on):
    class Req:
        def __init__(self, ip):
            self.client = type("C", (), {"host": ip})()
            self.headers = {}

    for _ in range(5):
        login_limiter(Req("1.1.1.1"))
    login_limiter(Req("2.2.2.2"))  # another IP is not affected
    with pytest.raises(HTTPException) as exc:
        login_limiter(Req("1.1.1.1"))
    assert exc.value.status_code == 429


def test_proxy_ip_uses_last_forwarded_entry(monkeypatch):
    """A client can fake the FIRST X-Forwarded-For entry, not the last one added by Render."""
    monkeypatch.setattr(ratelimit, "TRUST_PROXY", True)

    class Req:
        client = type("C", (), {"host": "10.0.0.1"})()
        headers = {"x-forwarded-for": "6.6.6.6, 203.0.113.9"}

    assert ratelimit.client_ip(Req()) == "203.0.113.9"


def test_proxy_header_ignored_locally():
    class Req:
        client = type("C", (), {"host": "127.0.0.1"})()
        headers = {"x-forwarded-for": "6.6.6.6"}

    assert ratelimit.client_ip(Req()) == "127.0.0.1"


def test_inactive_product_error_hides_name(client, auth_headers):
    body = {"sku": "SECRET", "name": "Unreleased iPhone 18", "price_sen": 100, "stock": 1}
    pid = client.post("/api/products", json=body, headers=auth_headers).json()["id"]
    client.post(f"/api/products/{pid}/deactivate", headers=auth_headers)
    r = client.post("/api/orders", json={"email": "b@example.com", "items": [{"product_id": pid, "quantity": 1}]})
    assert r.status_code == 409
    assert "iPhone" not in r.text and str(pid) in r.json()["detail"]


def test_malformed_hash_is_401_not_500(client, db, staff):
    db.scalar(select(Staff)).password_hash = "not-a-bcrypt-hash"
    db.commit()
    assert login(client, STAFF_PASSWORD).status_code == 401
    assert verify_password("x", "garbage") is False


@pytest.mark.parametrize("path", ["/", "/admin", "/health"])
def test_head_allowed(client, path):
    assert client.head(path).status_code == 200


# ---------- #19: rate-limit bypass on Render ----------
def test_cloudflare_ip_preferred_over_spoofable_xff(monkeypatch):
    """Render passes the client's X-Forwarded-For through, so a spoofed value must not win."""
    monkeypatch.setattr(ratelimit, "TRUST_PROXY", True)

    class Req:
        client = type("C", (), {"host": "10.0.0.1"})()
        headers = {"x-forwarded-for": "6.6.6.6, 1.2.3.4", "cf-connecting-ip": "203.0.113.9"}

    assert ratelimit.client_ip(Req()) == "203.0.113.9"


def test_spoofed_xff_cannot_bypass_login_limit(client, staff, limits_on, monkeypatch):
    monkeypatch.setattr(ratelimit, "TRUST_PROXY", True)
    codes = []
    for i in range(6):
        headers = {"X-Forwarded-For": f"6.6.6.{i}", "CF-Connecting-IP": "203.0.113.9"}
        r = client.post(
            "/api/auth/login", json={"email": STAFF_EMAIL, "password": "wrong"}, headers=headers
        )
        codes.append(r.status_code)
    assert codes == [401] * 5 + [429]


def test_limiter_forgets_idle_ips(limits_on):
    class Req:
        def __init__(self, ip):
            self.client = type("C", (), {"host": ip})()
            self.headers = {}

    for n in range(1200):
        login_limiter(Req(f"10.0.{n // 256}.{n % 256}"))
    login_limiter.window = 0  # everything is now "old"
    try:
        login_limiter(Req("9.9.9.9"))
        assert len(login_limiter._hits) <= 2
    finally:
        login_limiter.window = 60


def test_client_ip_debug_is_staff_only(client, auth_headers):
    assert client.get("/api/auth/client-ip").status_code == 401
    r = client.get("/api/auth/client-ip", headers=auth_headers)
    assert r.status_code == 200 and "rate_limit_key" in r.json()
