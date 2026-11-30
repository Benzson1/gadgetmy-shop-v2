from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import require_staff
from app.db import get_db
from app.models import Order, Product, Staff
from app.schemas import DashboardOut

router = APIRouter(tags=["dashboard"])

# Malaysia is UTC+8 all year (no daylight saving), so a fixed offset is exact.
MYT = timezone(timedelta(hours=8), "MYT")


def today_range_utc(now: datetime | None = None) -> tuple[datetime, datetime]:
    """Start/end of 'today' in Malaysia, converted to UTC (how created_at is stored)."""
    now = now or datetime.now(timezone.utc)
    start_myt = now.astimezone(MYT).replace(hour=0, minute=0, second=0, microsecond=0)
    start = start_myt.astimezone(timezone.utc)
    return start, start + timedelta(days=1)


@router.get("/api/dashboard", response_model=DashboardOut)
def dashboard(db: Session = Depends(get_db), _staff: Staff = Depends(require_staff)):
    start, end = today_range_utc()
    today = (Order.created_at >= start, Order.created_at < end)

    orders_today = db.scalar(select(func.count()).select_from(Order).where(*today))
    revenue = db.scalar(
        select(func.coalesce(func.sum(Order.total_sen), 0)).where(
            *today, Order.status != "cancelled"
        )
    )
    low_stock = db.scalar(
        select(func.count())
        .select_from(Product)
        .where(Product.is_active, Product.stock <= Product.low_stock_threshold)
    )
    return DashboardOut(
        orders_today=orders_today, revenue_today_sen=revenue, low_stock_count=low_stock
    )
