from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

# SQLite returns naive datetimes; we always store UTC, so mark them as UTC in API output.
UTCDatetime = Annotated[
    datetime, AfterValidator(lambda d: d if d.tzinfo else d.replace(tzinfo=timezone.utc))
]


# ---------- Auth ----------
class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class StaffOut(BaseModel):
    id: int
    email: str


# ---------- Products ----------
# strict=True: 12.5 or "12" is rejected instead of silently converted.
Sen = Annotated[int, Field(strict=True, gt=0, le=100_000_000)]
NonNegInt = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]
Sku = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: Sku
    name: Name
    price_sen: Sen
    stock: NonNegInt = 0
    low_stock_threshold: NonNegInt = 5


class ProductUpdate(BaseModel):
    # No `stock` here: stock only changes through /adjust (with a reason) or orders.
    model_config = ConfigDict(extra="forbid")
    name: Name | None = None
    price_sen: Sen | None = None
    low_stock_threshold: NonNegInt | None = None


class ProductPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sku: str
    name: str
    price_sen: int
    stock: int


class ProductAdmin(ProductPublic):
    low_stock_threshold: int
    is_active: bool
    is_low_stock: bool


# ---------- Inventory ----------
class AdjustIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    delta: Annotated[int, Field(strict=True, ge=-1_000_000, le=1_000_000)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class MovementOut(BaseModel):
    id: int
    delta: int
    reason: str
    staff_email: str | None
    order_id: int | None
    created_at: UTCDatetime


# ---------- Orders ----------
MAX_ITEMS_PER_ORDER = 20


class OrderItemIn(BaseModel):
    product_id: Annotated[int, Field(strict=True, gt=0)]
    quantity: Annotated[int, Field(strict=True, ge=1, le=10)]


class OrderCreate(BaseModel):
    # Extra fields (e.g. a client-sent "price") are ignored: price always comes from the DB.
    email: EmailStr
    items: Annotated[list[OrderItemIn], Field(min_length=1, max_length=MAX_ITEMS_PER_ORDER)]

    @model_validator(mode="after")
    def max_total_quantity(self):
        if sum(i.quantity for i in self.items) > MAX_ITEMS_PER_ORDER:
            raise ValueError(f"An order can contain at most {MAX_ITEMS_PER_ORDER} items")
        return self


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: int
    product_name: str
    quantity: int
    unit_price_sen: int


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    status: str
    total_sen: int
    created_at: UTCDatetime
    items: list[OrderItemOut]


class StatusIn(BaseModel):
    status: Literal["paid", "shipped"]


class DashboardOut(BaseModel):
    orders_today: int
    revenue_today_sen: int
    low_stock_count: int
