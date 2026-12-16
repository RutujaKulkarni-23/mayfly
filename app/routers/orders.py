from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models import Order
from app.schemas import (
    CustomerOut,
    OrderDetailOut,
    OrderItemOut,
    OrderListOut,
    OrderStatus,
    OrderSummaryOut,
    format_money,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


def _compute_total(order: Order) -> Decimal:
    return sum(
        (Decimal(item.quantity) * item.unit_price for item in order.items),
        Decimal("0.00"),
    )


@router.get("", response_model=OrderListOut)
def list_orders(
    status: OrderStatus | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> OrderListOut:
    filters = [Order.status == status.value] if status is not None else []

    count_stmt = select(func.count()).select_from(Order).where(*filters)
    total_count = db.scalar(count_stmt) or 0

    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(*filters)
        .order_by(Order.id)
        .limit(limit)
        .offset(offset)
    )
    orders = db.scalars(stmt).all()

    items = [
        OrderSummaryOut(
            id=order.id,
            status=OrderStatus(order.status),
            customer_id=order.customer_id,
            total=format_money(_compute_total(order)),
        )
        for order in orders
    ]
    return OrderListOut(items=items, limit=limit, offset=offset, count=total_count)


@router.get("/{order_id}", response_model=OrderDetailOut)
def get_order(
    order_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
) -> OrderDetailOut:
    stmt = (
        select(Order)
        .options(selectinload(Order.customer), selectinload(Order.items))
        .where(Order.id == order_id)
    )
    order = db.scalar(stmt)
    if order is None:
        raise HTTPException(status_code=404, detail=f"Order {order_id} not found")

    return OrderDetailOut(
        id=order.id,
        status=OrderStatus(order.status),
        customer=CustomerOut(id=order.customer.id, name=order.customer.name),
        items=[
            OrderItemOut(
                description=item.description,
                quantity=item.quantity,
                unit_price=format_money(item.unit_price),
            )
            for item in order.items
        ],
        total=format_money(_compute_total(order)),
    )
