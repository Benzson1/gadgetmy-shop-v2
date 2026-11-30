from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Order, OrderItem, Product, StockMovement
from app.schemas import OrderCreate, OrderOut

router = APIRouter(tags=["orders"])


@router.post("/api/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(body: OrderCreate, db: Session = Depends(get_db)):
    ids = [i.product_id for i in body.items]
    if len(set(ids)) != len(ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Each product may appear only once")

    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(ids)))}
    missing = [pid for pid in ids if pid not in products]
    if missing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Product {missing[0]} not found")
    inactive = [products[pid].name for pid in ids if not products[pid].is_active]
    if inactive:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{inactive[0]} is no longer available")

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
