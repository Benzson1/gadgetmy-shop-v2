import pytest

from tests.conftest import STAFF_EMAIL


@pytest.fixture
def pid(client, auth_headers):
    body = {"sku": "IP15", "name": "iPhone 15", "price_sen": 129900, "stock": 5}
    return client.post("/api/products", json=body, headers=auth_headers).json()["id"]


def adjust(client, headers, pid, delta, reason="restock"):
    return client.post(
        f"/api/products/{pid}/adjust", json={"delta": delta, "reason": reason}, headers=headers
    )


def movements(client, headers, pid):
    return client.get(f"/api/products/{pid}/movements", headers=headers).json()


def test_add_stock(client, auth_headers, pid):
    r = adjust(client, auth_headers, pid, 3)
    assert r.status_code == 200 and r.json()["stock"] == 8
    m = movements(client, auth_headers, pid)
    assert len(m) == 2  # initial stock + this one
    assert m[0]["delta"] == 3 and m[0]["reason"] == "restock"


def test_remove_stock(client, auth_headers, pid):
    r = adjust(client, auth_headers, pid, -2, "damaged")
    assert r.status_code == 200 and r.json()["stock"] == 3


def test_remove_to_exactly_zero(client, auth_headers, pid):
    assert adjust(client, auth_headers, pid, -5, "sold offline").json()["stock"] == 0


def test_never_below_zero(client, auth_headers, pid):
    r = adjust(client, auth_headers, pid, -6, "oops")
    assert r.status_code == 409
    assert client.get(f"/api/products/{pid}").json()["stock"] == 5
    assert len(movements(client, auth_headers, pid)) == 1  # only initial stock


@pytest.mark.parametrize("reason", ["", "   "])
def test_reason_required(client, auth_headers, pid, reason):
    assert adjust(client, auth_headers, pid, 1, reason).status_code == 422


def test_reason_missing_field(client, auth_headers, pid):
    r = client.post(f"/api/products/{pid}/adjust", json={"delta": 1}, headers=auth_headers)
    assert r.status_code == 422


def test_delta_zero_400(client, auth_headers, pid):
    assert adjust(client, auth_headers, pid, 0).status_code == 400


def test_delta_must_be_integer(client, auth_headers, pid):
    assert adjust(client, auth_headers, pid, 1.5).status_code == 422


def test_missing_product_404(client, auth_headers):
    assert adjust(client, auth_headers, 9999, 1).status_code == 404


def test_adjust_requires_login(client, pid):
    assert adjust(client, {}, pid, 1).status_code == 401


def test_movements_require_login(client, pid):
    assert client.get(f"/api/products/{pid}/movements").status_code == 401


def test_history_newest_first_with_staff(client, auth_headers, pid):
    adjust(client, auth_headers, pid, 3, "restock")
    adjust(client, auth_headers, pid, -1, "damaged")
    m = movements(client, auth_headers, pid)
    assert [x["reason"] for x in m] == ["damaged", "restock", "initial stock"]
    assert all(x["staff_email"] == STAFF_EMAIL for x in m)
    assert m[0]["created_at"]
