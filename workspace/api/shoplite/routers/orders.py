"""订单与统计接口。"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import settings
from ..db import get_session
from ..errors import ApiError
from ..models import Order, OrderItem, Product
from ..schemas import OrderOut, StatsSummary
from ..serializers import order_detail

router = APIRouter()


def _validate_order_payload(payload) -> tuple[str, list[tuple[int, int]]]:
    if not isinstance(payload, dict):
        raise ApiError(400, "invalid_json", "请求体必须是 JSON 对象")

    customer_name = payload.get("customer_name")
    if not isinstance(customer_name, str) or not (1 <= len(customer_name.strip()) <= 40):
        raise ApiError(400, "invalid_customer_name", "customer_name 必须是 1–40 个字符")
    customer_name = customer_name.strip()

    items = payload.get("items")
    if not isinstance(items, list) or not (1 <= len(items) <= settings.MAX_ORDER_ITEMS):
        raise ApiError(400, "invalid_items", f"items 必须是 1–{settings.MAX_ORDER_ITEMS} 项的数组")

    parsed: list[tuple[int, int]] = []
    seen: set[int] = set()
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ApiError(400, "invalid_items", f"items[{idx}] 必须是对象")
        product_id = item.get("product_id")
        qty = item.get("qty")
        if not isinstance(product_id, int) or isinstance(product_id, bool) or product_id <= 0:
            raise ApiError(400, "invalid_product_id", f"items[{idx}].product_id 必须是正整数")
        if not isinstance(qty, int) or isinstance(qty, bool) or not (1 <= qty <= settings.MAX_ITEM_QTY):
            raise ApiError(400, "invalid_qty", f"items[{idx}].qty 必须是 1–{settings.MAX_ITEM_QTY} 的整数")
        if product_id in seen:
            raise ApiError(400, "duplicate_product", f"product_id {product_id} 重复出现")
        seen.add(product_id)
        parsed.append((product_id, qty))
    return customer_name, parsed


@router.post("/orders", response_model=OrderOut, status_code=201)
async def create_order(request: Request, session: Session = Depends(get_session)):
    try:
        payload = await request.json()
    except Exception:
        raise ApiError(400, "invalid_json", "请求体不是合法的 JSON")

    customer_name, parsed = _validate_order_payload(payload)

    products = {
        p.id: p for p in session.scalars(select(Product).where(Product.id.in_([pid for pid, _ in parsed]))).all()
    }
    for product_id, qty in parsed:
        product = products.get(product_id)
        if product is None:
            raise ApiError(400, "unknown_product", f"商品不存在：{product_id}")
        if not product.is_active:
            raise ApiError(400, "product_inactive", f"商品已下架：{product_id}")
        if product.stock < qty:
            raise ApiError(409, "insufficient_stock", f"商品 {product.sku} 库存不足（剩余 {product.stock}）")

    now = datetime.now(timezone.utc)
    order = Order(order_no="", customer_name=customer_name, created_at=now)
    session.add(order)
    session.flush()
    order.order_no = f"SL-{now:%Y%m%d}-{order.id:04d}"

    for product_id, qty in parsed:
        product = products[product_id]
        session.add(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                qty=qty,
                unit_price_cents=product.price_cents,
            )
        )
        product.stock -= qty

    session.commit()
    return order_detail(order, session)


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, session: Session = Depends(get_session)):
    order = session.get(Order, order_id)
    if order is None:
        raise ApiError(404, "not_found", f"订单不存在：{order_id}")
    return order_detail(order, session)


@router.get("/stats/summary", response_model=StatsSummary)
def stats_summary(session: Session = Depends(get_session)):
    product_count = session.scalar(select(func.count()).select_from(Product)) or 0
    active_product_count = (
        session.scalar(select(func.count()).select_from(Product).where(Product.is_active.is_(True))) or 0
    )
    low_stock_count = (
        session.scalar(
            select(func.count())
            .select_from(Product)
            .where(Product.is_active.is_(True), Product.stock <= settings.LOW_STOCK_THRESHOLD)
        )
        or 0
    )
    order_count = session.scalar(select(func.count()).select_from(Order)) or 0
    revenue_cents = session.scalar(
        select(func.coalesce(func.sum(OrderItem.qty * OrderItem.unit_price_cents), 0))
    ) or 0
    return {
        "product_count": int(product_count),
        "active_product_count": int(active_product_count),
        "low_stock_count": int(low_stock_count),
        "order_count": int(order_count),
        "revenue_cents": int(revenue_cents),
    }