from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth import require_staff
from app.db import get_db
from app.models import Order, OrderItem, Product, Staff, StockMovement
from app.ratelimit import order_limiter
from app.schemas import OrderCreate, OrderOut, StatusIn

router = APIRouter(tags=["orders"])

# The only allowed forward moves: new status -> the status it must come from.
PREVIOUS_STATUS = {"paid": "pending", "shipped": "paid"}
CANCELLABLE = ("pending", "paid")


def _get_order_or_404(db: Session, order_id: int) -> Order:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return order


@router.post(
    "/api/orders",
    response_model=OrderOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(order_limiter)],  # stops scripts hoarding limited stock
)
def create_order(body: OrderCreate, db: Session = Depends(get_db)):
    ids = [i.product_id for i in body.items]
    if len(set(ids)) != len(ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Each product may appear only once")

    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(ids)))}
    missing = [pid for pid in ids if pid not in products]
    if missing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Product {missing[0]} not found")
    inactive = [pid for pid in ids if not products[pid].is_active]
    if inactive:
        # Id only: don't leak names of hidden products to anyone guessing ids.
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Product {inactive[0]} is no longer available"
        )

    # Price comes from the DB, never from the client.
    order = Order(
        email=body.email.lower(),
        status="pending",
        total_sen=sum(products[i.product_id].price_sen * i.quantity for i in body.items),
    )
    db.add(order)
    db.flush()  # get order.id

    # Sorted by id so concurrent orders lock rows in the same order (avoids deadlocks on Postgres).
    for item in sorted(body.items, key=lambda i: i.product_id):
        product = products[item.product_id]
        # The core no-oversell rule: the DB only decrements if enough stock is left RIGHT NOW.
        result = db.execute(
            update(Product)
            .where(
                Product.id == product.id,
                Product.stock >= item.quantity,
                Product.is_active,
            )
            .values(stock=Product.stock - item.quantity)
        )
        if result.rowcount != 1:
            name = product.name
            db.rollback()  # undo the whole order, including items already decremented
            raise HTTPException(status.HTTP_409_CONFLICT, f"Not enough stock for {name}")

        db.add(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                quantity=item.quantity,
                unit_price_sen=product.price_sen,
            )
        )
        db.add(
            StockMovement(
                product_id=product.id,
                delta=-item.quantity,
                reason=f"order #{order.id}",
                order_id=order.id,
            )
        )

    db.commit()
    db.refresh(order)
    return order


# ---------- Staff ----------
@router.get("/api/orders", response_model=list[OrderOut])
def list_orders(
    status_filter: Literal["pending", "paid", "shipped", "cancelled"] | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    _staff: Staff = Depends(require_staff),
):
    stmt = select(Order).order_by(Order.created_at.desc(), Order.id.desc()).limit(200)
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    return db.scalars(stmt).all()


@router.get("/api/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, db: Session = Depends(get_db), _staff: Staff = Depends(require_staff)):
    return _get_order_or_404(db, order_id)


@router.post("/api/orders/{order_id}/status", response_model=OrderOut)
def change_status(
    order_id: int,
    body: StatusIn,
    db: Session = Depends(get_db),
    _staff: Staff = Depends(require_staff),
):
    _get_order_or_404(db, order_id)
    required = PREVIOUS_STATUS[body.status]
    # Conditional UPDATE: only moves if the order is still in the required status,
    # so two staff clicking at once can't both succeed.
    result = db.execute(
        update(Order)
        .where(Order.id == order_id, Order.status == required)
        .values(status=body.status)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Order must be '{required}' to become '{body.status}'"
        )
    db.commit()
    order = db.get(Order, order_id)
    db.refresh(order)
    return order


@router.post("/api/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: int,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_staff),
):
    _get_order_or_404(db, order_id)
    # Claim the cancellation first; a second cancel finds status='cancelled' and gets 409,
    # so stock can never be restored twice.
    result = db.execute(
        update(Order)
        .where(Order.id == order_id, Order.status.in_(CANCELLABLE))
        .values(status="cancelled")
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Only pending or paid orders can be cancelled")

    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order_id)).all()
    for item in items:
        db.execute(
            update(Product)
            .where(Product.id == item.product_id)
            .values(stock=Product.stock + item.quantity)
        )
        db.add(
            StockMovement(
                product_id=item.product_id,
                delta=item.quantity,
                reason=f"cancel order #{order_id}",
                staff_id=staff.id,
                order_id=order_id,
            )
        )
    db.commit()  # status change + stock restore + movements in one transaction
    order = db.get(Order, order_id)
    db.refresh(order)
    return order
