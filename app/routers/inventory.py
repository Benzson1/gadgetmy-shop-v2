from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth import require_staff
from app.db import get_db
from app.models import Product, Staff, StockMovement
from app.routers.products import get_product_or_404
from app.schemas import AdjustIn, MovementOut, ProductAdmin

router = APIRouter(tags=["inventory"])


@router.post("/api/products/{product_id}/adjust", response_model=ProductAdmin)
def adjust_stock(
    product_id: int,
    body: AdjustIn,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_staff),
):
    get_product_or_404(db, product_id)
    if body.delta == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "delta must not be 0")

    # Conditional UPDATE: the DB checks stock + delta >= 0 atomically,
    # so two staff adjusting at the same time can't push stock below 0.
    result = db.execute(
        update(Product)
        .where(Product.id == product_id, Product.stock + body.delta >= 0)
        .values(stock=Product.stock + body.delta)
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Stock cannot go below 0")

    db.add(
        StockMovement(
            product_id=product_id, delta=body.delta, reason=body.reason, staff_id=staff.id
        )
    )
    db.commit()  # stock change + movement row in one transaction
    product = db.get(Product, product_id)
    db.refresh(product)
    return product


@router.get("/api/products/{product_id}/movements", response_model=list[MovementOut])
def list_movements(
    product_id: int,
    db: Session = Depends(get_db),
    _staff: Staff = Depends(require_staff),
):
    get_product_or_404(db, product_id)
    rows = db.execute(
        select(StockMovement, Staff.email)
        .outerjoin(Staff, Staff.id == StockMovement.staff_id)
        .where(StockMovement.product_id == product_id)
        .order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
    ).all()
    return [
        MovementOut(
            id=m.id,
            delta=m.delta,
            reason=m.reason,
            staff_email=email,
            order_id=m.order_id,
            created_at=m.created_at,
        )
        for m, email in rows
    ]
