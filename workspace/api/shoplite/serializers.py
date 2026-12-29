"""ORM 对象 → 响应字典。"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Order, OrderItem, Product


def iso(dt):
    return dt.isoformat() if dt is not None else None


def product_summary(p: Product) -> dict:
    return {
        "id": p.id,
        "sku": p.sku,
        "name": p.name,
        "category": p.category.slug if p.category is not None else None,
        "price_cents": p.price_cents,
        "stock": p.stock,
        "is_active": p.is_active,
    }


def product_detail(p: Product) -> dict:
    data = product_summary(p)
    data.update({"description": p.description, "created_at": iso(p.created_at)})
    return data


def order_detail(order: Order, session: Session) -> dict:
    rows = session.execute(
        select(OrderItem, Product)
        .join(Product, Product.id == OrderItem.product_id)
        .where(OrderItem.order_id == order.id)
        .order_by(OrderItem.id)
    ).all()
    items = [
        {
            "product_id": p.id,
            "sku": p.sku,
            "name": p.name,
            "qty": item.qty,
            "unit_price_cents": item.unit_price_cents,
            "subtotal_cents": item.qty * item.unit_price_cents,
        }
        for item, p in rows
    ]
    return {
        "id": order.id,
        "order_no": order.order_no,
        "customer_name": order.customer_name,
        "created_at": iso(order.created_at),
        "total_cents": sum(i["subtotal_cents"] for i in items),
        "items": items,
    }