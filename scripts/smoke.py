"""Smoke test against a RUNNING server (local or Render).

Usage (PowerShell):
    $env:BASE_URL="http://127.0.0.1:8000"
    $env:STAFF_EMAIL="admin@gadgetmy.com"; $env:STAFF_PASSWORD="..."
    python -m scripts.smoke

It creates a product with a unique SKU and deactivates it at the end.
"""

import os
import sys
import time

import httpx

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000").rstrip("/")
EMAIL = os.environ.get("STAFF_EMAIL", "")
PASSWORD = os.environ.get("STAFF_PASSWORD", "")

failures = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global failures
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        failures += 1


def main() -> None:
    if not EMAIL or not PASSWORD:
        sys.exit("Set STAFF_EMAIL and STAFF_PASSWORD")

    c = httpx.Client(base_url=BASE_URL, timeout=30)

    r = c.get("/health")
    check("GET /health -> 200", r.status_code == 200, r.text)
    check("GET /docs -> 200", c.get("/docs").status_code == 200)

    # --- #2 auth ---
    r = c.post("/api/auth/login", json={"email": EMAIL, "password": "wrong-password"})
    check("login wrong password -> 401", r.status_code == 401, r.text)
    check("GET /api/auth/me without token -> 401", c.get("/api/auth/me").status_code == 401)
    r = c.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    check("login correct -> 200", r.status_code == 200, r.text)
    if r.status_code != 200:
        sys.exit(1)
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    check("GET /api/auth/me with token -> 200", c.get("/api/auth/me", headers=h).status_code == 200)

    # --- #3 products ---
    sku = f"SMOKE-{int(time.time())}"
    body = {"sku": sku, "name": f"Smoke Test {sku}", "price_sen": 129900, "stock": 5}
    r = c.post("/api/products", json={**body, "price_sen": 0}, headers=h)
    check("create price 0 -> 422", r.status_code == 422, r.text)
    r = c.post("/api/products", json=body)
    check("create without token -> 401", r.status_code == 401, r.text)
    r = c.post("/api/products", json=body, headers=h)
    check("create product -> 201", r.status_code == 201, r.text)
    pid = r.json()["id"]
    r = c.post("/api/products", json=body, headers=h)
    check("duplicate SKU -> 409", r.status_code == 409, r.text)
    r = c.get("/api/products", params={"q": sku})
    check("public search finds it", [p["sku"] for p in r.json()] == [sku], r.text)

    # --- #4 inventory ---
    r = c.post(f"/api/products/{pid}/adjust", json={"delta": 3, "reason": "smoke restock"}, headers=h)
    check("adjust +3 -> stock 8", r.status_code == 200 and r.json()["stock"] == 8, r.text)
    r = c.post(f"/api/products/{pid}/adjust", json={"delta": -99, "reason": "too much"}, headers=h)
    check("adjust below 0 -> 409", r.status_code == 409, r.text)
    r = c.post(f"/api/products/{pid}/adjust", json={"delta": 1, "reason": "  "}, headers=h)
    check("adjust blank reason -> 422", r.status_code == 422, r.text)
    r = c.get(f"/api/products/{pid}/movements", headers=h)
    check("movements has 2 rows", r.status_code == 200 and len(r.json()) == 2, r.text)

    # --- #5 checkout (stock is 8 now) ---
    def buy(qty, email="smoke@example.com"):
        return c.post("/api/orders", json={"email": email, "items": [{"product_id": pid, "quantity": qty}]})

    r = buy(1, email="bad-email")
    check("checkout bad email -> 422", r.status_code == 422, r.text)
    r = buy(9)
    check("checkout more than stock -> 409", r.status_code == 409, r.text)
    r = buy(2)
    check("checkout 2 -> 201 pending", r.status_code == 201 and r.json()["status"] == "pending", r.text)
    order_a = r.json()["id"]
    r = buy(1)
    order_b = r.json()["id"]
    r = c.get("/api/products", params={"q": sku})
    check("stock after 2 orders = 5", r.json()[0]["stock"] == 5, r.text)

    # --- #6 status / cancel / dashboard ---
    st = lambda oid, s: c.post(f"/api/orders/{oid}/status", json={"status": s}, headers=h)  # noqa: E731
    check("pending -> shipped -> 409", st(order_a, "shipped").status_code == 409)
    check("pending -> paid -> 200", st(order_a, "paid").status_code == 200)
    check("paid -> shipped -> 200", st(order_a, "shipped").status_code == 200)
    r = c.post(f"/api/orders/{order_a}/cancel", headers=h)
    check("cancel shipped -> 409", r.status_code == 409, r.text)
    r = c.post(f"/api/orders/{order_b}/cancel", headers=h)
    check("cancel pending -> 200", r.status_code == 200, r.text)
    r = c.post(f"/api/orders/{order_b}/cancel", headers=h)
    check("cancel twice -> 409", r.status_code == 409, r.text)
    r = c.get("/api/products", params={"q": sku})
    check("stock restored to 6", r.json()[0]["stock"] == 6, r.text)
    r = c.get("/api/dashboard", headers=h)
    check(
        "dashboard -> 200 with numbers",
        r.status_code == 200 and r.json()["orders_today"] >= 2,
        r.text,
    )
    check("dashboard without token -> 401", c.get("/api/dashboard").status_code == 401)

    # --- #7 pages ---
    for page in ("/", "/admin"):
        r = c.get(page)
        check(
            f"GET {page} -> 200 with CSP",
            r.status_code == 200 and "default-src 'self'" in r.headers.get("content-security-policy", ""),
            str(r.status_code),
        )

    # --- cleanup ---
    r = c.post(f"/api/products/{pid}/deactivate", headers=h)
    check("deactivate -> 200", r.status_code == 200, r.text)
    r = c.get("/api/products", params={"q": sku})
    check("deactivated hidden from public", r.json() == [], r.text)
    c.post("/api/auth/logout", headers=h)
    check("token rejected after logout", c.get("/api/auth/me", headers=h).status_code == 401)

    print(f"\n{'ALL PASSED' if failures == 0 else f'{failures} FAILED'}  ({BASE_URL})")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
