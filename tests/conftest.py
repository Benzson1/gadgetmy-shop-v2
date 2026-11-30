import os
import tempfile

# Must be set BEFORE importing the app, so tests never touch the dev DB.
# CI also sets TEST_DATABASE_URL to a throwaway Postgres to test the production DB engine.
_tmp_dir = tempfile.mkdtemp(prefix="gadgetmy-test-")
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{_tmp_dir}/test.db"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Staff  # noqa: E402
from app.ratelimit import ALL_LIMITERS  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    """Every test starts with empty tables."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def no_rate_limits():
    """Tests share one IP ("testclient"), so limits are off unless a test turns them on."""
    for limiter in ALL_LIMITERS:
        limiter.reset()
        limiter.enabled = False
    yield
    for limiter in ALL_LIMITERS:
        limiter.reset()
        limiter.enabled = True


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


STAFF_EMAIL = "staff@gadgetmy.com"
STAFF_PASSWORD = "correct-horse-123"


@pytest.fixture
def staff(db):
    s = Staff(email=STAFF_EMAIL, password_hash=hash_password(STAFF_PASSWORD))
    db.add(s)
    db.commit()
    return s


@pytest.fixture
def auth_headers(client, staff):
    r = client.post("/api/auth/login", json={"email": STAFF_EMAIL, "password": STAFF_PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
