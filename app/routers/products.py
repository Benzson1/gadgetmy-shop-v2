from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import require_staff
from app.db import get_db
from app.models import Product, Staff, StockMovement
from app.schemas import ProductAdmin, ProductCreate, ProductPublic, ProductUpdate

router = APIRouter(tags=["products"])


def _search(stmt, q: str | None):
    if q and q.strip():
        q = q.strip()
        stmt = stmt.where(
            or_(
                Product.name.icontains(q, autoescape=True),
                Product.sku.icontains(q, autoescape=True),
            )
        )
    return stmt.order_by(Product.name)


def get_product_or_404(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


# ---------- Public ----------
@router.get("/api/products", response_model=list[ProductPublic])
def list_active_products(q: str | None = None, db: Session = Depends(get_db)):
    return db.scalars(_search(select(Product).where(Product.is_active), q)).all()


@router.get("/api/products/{product_id}", response_model=ProductPublic)
def get_active_product(product_id: int, db: Session = Depends(get_db)):
    product = get_product_or_404(db, product_id)
    if not product.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


# ---------- Staff ----------
@router.get("/api/admin/products", response_model=list[ProductAdmin])
def list_all_products(
    q: str | None = None,
    db: Session = Depends(get_db),
    _staff: Staff = Depends(require_staff),
):
    return db.scalars(_search(select(Product), q)).all()


@router.post("/api/products", response_model=ProductAdmin, status_code=status.HTTP_201_CREATED)
def create_product(
    body: ProductCreate,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_staff),
):
    sku = body.sku.upper()
    if db.scalar(select(Product.id).where(Product.sku == sku)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"SKU {sku} already exists")

    product = Product(**body.model_dump(exclude={"sku"}), sku=sku)
    db.add(product)
    try:
        db.flush()  # get product.id
        if product.stock > 0:
            db.add(
                StockMovement(
                    product_id=product.id,
                    delta=product.stock,
                    reason="initial stock",
                    staff_id=staff.id,
                )
            )
        db.commit()
    except IntegrityError:  # two requests with the same SKU at the same time
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, f"SKU {sku} already exists")
    return product


@router.patch("/api/products/{product_id}", response_model=ProductAdmin)
def update_product(
    product_id: int,
    body: ProductUpdate,
    db: Session = Depends(get_db),
    _staff: Staff = Depends(require_staff),
):
    product = get_product_or_404(db, product_id)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(product, field, value)
    db.commit()
    return product


@router.post("/api/products/{product_id}/deactivate", response_model=ProductAdmin)
def deactivate_product(
    product_id: int,
    db: Session = Depends(get_db),
    _staff: Staff = Depends(require_staff),
):
    product = get_product_or_404(db, product_id)
    product.is_active = False
    db.commit()
    return product
