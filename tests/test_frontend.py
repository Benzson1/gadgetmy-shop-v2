import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "static"


@pytest.mark.parametrize("path", ["/", "/admin"])
def test_pages_served_with_security_headers(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert r.headers["content-security-policy"].startswith("default-src 'self'")
    assert r.headers["x-content-type-options"] == "nosniff"


def test_static_assets_served(client):
    for f in ["common.js", "store.js", "admin.js", "style.css"]:
        assert client.get(f"/static/{f}").status_code == 200


def test_docs_still_works(client):
    assert client.get("/docs").status_code == 200


def test_no_unsafe_dom_apis_in_frontend():
    """XSS guard: data must be inserted with textContent / text nodes only."""
    for js in STATIC.glob("*.js"):
        code = js.read_text(encoding="utf-8")
        code = re.sub(r'"innerHTML is not allowed"|key === "innerHTML"', "", code)  # the guard itself
        for bad in ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("]:
            assert bad not in code, f"{bad} found in {js.name}"


def test_no_inline_scripts_or_styles():
    """CSP default-src 'self' blocks inline code, so pages must not rely on it."""
    for html in STATIC.glob("*.html"):
        text = html.read_text(encoding="utf-8")
        assert "<script>" not in text and " onclick=" not in text and "style=" not in text, html.name


def test_api_returns_utc_timestamps(client, auth_headers):
    body = {"sku": "T", "name": "T", "price_sen": 100, "stock": 1}
    pid = client.post("/api/products", json=body, headers=auth_headers).json()["id"]
    m = client.get(f"/api/products/{pid}/movements", headers=auth_headers).json()[0]
    assert m["created_at"].endswith(("Z", "+00:00"))
