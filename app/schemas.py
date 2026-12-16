from decimal import Decimal
from enum import Enum

from pydantic import BaseModel


class OrderStatus(str, Enum):
    pending = "pending"
    paid = "paid"
    shipped = "shipped"
    cancelled = "cancelled"


def format_money(value: Decimal | None) -> str:
    """Format a Decimal currency value as a two-decimal string (never float)."""
    amount = value if value is not None else Decimal("0.00")
    return f"{amount.quantize(Decimal('0.01'))}"


class CustomerOut(BaseModel):
    id: int
    name: str


class OrderItemOut(BaseModel):
    description: str
    quantity: int
    unit_price: str


class OrderDetailOut(BaseModel):
    id: int
    status: OrderStatus
    customer: CustomerOut
    items: list[OrderItemOut]
    total: str


class OrderSummaryOut(BaseModel):
    id: int
    status: OrderStatus
    customer_id: int
    total: str


class OrderListOut(BaseModel):
    items: list[OrderSummaryOut]
    limit: int
    offset: int
    count: int


class MetaOut(BaseModel):
    app: str
    environment: str
    pr_number: int | None
    commit_sha: str
    image_tag: str


class HealthOut(BaseModel):
    status: str


class ReadyOut(BaseModel):
    status: str
    database: str
