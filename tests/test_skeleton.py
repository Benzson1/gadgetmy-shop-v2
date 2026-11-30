import pytest
from sqlalchemy.exc import IntegrityError

from app.db import DATABASE_URL, normalize_db_url
from app.models import Product


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_tests_use_separate_db():
    assert "gadgetmy-test-" in DATABASE_URL
    assert "gadgetmy.db" not in DATABASE_URL


@pytest.mark.parametrize(
    "url, expected",
    [
        ("postgresql://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("postgres://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("sqlite:///./gadgetmy.db", "sqlite:///./gadgetmy.db"),
    ],
)
def test_normalize_db_url(url, expected):
    assert normalize_db_url(url) == expected


@pytest.mark.parametrize("price", [0, -100])
def test_db_rejects_non_positive_price(db, price):
    db.add(Product(sku="X1", name="Test", price_sen=price, stock=1))
    with pytest.raises(IntegrityError):
        db.commit()


def test_db_rejects_negative_stock(db):
    db.add(Product(sku="X1", name="Test", price_sen=100, stock=-1))
    with pytest.raises(IntegrityError):
        db.commit()


def test_db_accepts_valid_product(db):
    db.add(Product(sku="X1", name="Test", price_sen=129900, stock=0))
    db.commit()
    assert db.query(Product).count() == 1
