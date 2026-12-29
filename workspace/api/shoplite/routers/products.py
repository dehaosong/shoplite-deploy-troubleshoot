"""商品 / 分类接口。"""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_session
from ..errors import ApiError
from ..models import Category, Product
from ..schemas import CategoryList, ProductDetail, ProductPage
from ..serializers import product_detail, product_summary

router = APIRouter()


def _parse_int(raw, name: str, *, minimum: int, maximum: int | None = None) -> int:
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        raise ApiError(400, f"invalid_{name}", f"{name} 必须是整数：{raw!r}")
    if value < minimum or (maximum is not None and value > maximum):
        rule = f"{minimum}..{maximum}" if maximum is not None else f">= {minimum}"
        raise ApiError(400, f"invalid_{name}", f"{name} 超出范围（{rule}）：{value}")
    return value


@router.get("/products", response_model=ProductPage)
def list_products(
    category: str | None = None,
    q: str | None = None,
    limit: str = "20",
    offset: str = "0",
    session: Session = Depends(get_session),
):
    lim = _parse_int(limit, "limit", minimum=1, maximum=100)
    off = _parse_int(offset, "offset", minimum=0)

    conditions = [Product.is_active.is_(True)]
    if category is not None:
        cat = session.scalar(select(Category).where(Category.slug == category))
        if cat is None:
            raise ApiError(400, "unknown_category", f"分类不存在：{category}")
        conditions.append(Product.category_id == cat.id)
    if q:
        conditions.append(Product.name.ilike(f"%{q.strip()}%"))

    total = session.scalar(select(func.count()).select_from(Product).where(*conditions)) or 0
    rows = session.scalars(
        select(Product).where(*conditions).order_by(Product.id).limit(lim).offset(off)
    ).all()
    return {
        "count": int(total),
        "limit": lim,
        "offset": off,
        "results": [product_summary(p) for p in rows],
    }


@router.get("/products/{product_id}", response_model=ProductDetail)
def get_product(product_id: int, session: Session = Depends(get_session)):
    product = session.get(Product, product_id)
    if product is None:
        raise ApiError(404, "not_found", f"商品不存在：{product_id}")
    return product_detail(product)


@router.get("/categories", response_model=CategoryList)
def list_categories(session: Session = Depends(get_session)):
    rows = session.execute(
        select(Category, func.count(Product.id))
        .outerjoin(Product, (Product.category_id == Category.id) & (Product.is_active.is_(True)))
        .group_by(Category.id)
        .order_by(Category.id)
    ).all()
    results = [
        {"id": c.id, "slug": c.slug, "name": c.name, "product_count": int(n)} for c, n in rows
    ]
    return {"count": len(results), "results": results}