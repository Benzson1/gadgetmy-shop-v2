from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import Staff, StaffSession
from tests.conftest import STAFF_EMAIL, STAFF_PASSWORD


def login(client, email=STAFF_EMAIL, password=STAFF_PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_correct_login_returns_token(client, staff):
    r = login(client)
    assert r.status_code == 200
    assert r.json()["access_token"]
    assert "password" not in r.text


def test_login_email_is_case_insensitive(client, staff):
    assert login(client, email=STAFF_EMAIL.upper()).status_code == 200


def test_wrong_password_401(client, staff):
    r = login(client, password="wrong")
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid email or password"


def test_unknown_email_401_same_message(client, staff):
    r = login(client, email="not-exist@x.com")
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid email or password"


def test_invalid_email_format_422(client):
    assert login(client, email="abc").status_code == 422


def test_me_without_token_401(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_with_bad_token_401(client):
    r = client.get("/api/auth/me", headers={"Authorization": "Bearer xyz"})
    assert r.status_code == 401


def test_me_with_valid_token(client, auth_headers):
    r = client.get("/api/auth/me", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["email"] == STAFF_EMAIL


def test_token_rejected_after_logout(client, auth_headers):
    assert client.post("/api/auth/logout", headers=auth_headers).status_code == 204
    assert client.get("/api/auth/me", headers=auth_headers).status_code == 401


def test_expired_token_rejected(client, auth_headers, db):
    for s in db.scalars(select(StaffSession)):
        s.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    assert client.get("/api/auth/me", headers=auth_headers).status_code == 401


def test_password_stored_as_bcrypt_hash(db, staff):
    row = db.scalar(select(Staff))
    assert row.password_hash != STAFF_PASSWORD
    assert row.password_hash.startswith("$2")


def test_token_stored_hashed(db, client, auth_headers):
    token = auth_headers["Authorization"].removeprefix("Bearer ")
    stored = db.scalar(select(StaffSession)).token_hash
    assert stored != token
    assert len(stored) == 64
