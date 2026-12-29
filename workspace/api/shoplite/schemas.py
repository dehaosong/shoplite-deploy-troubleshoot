"""Pydantic 响应模型（API 对外契约）。"""
from typing import Optional

from pydantic import BaseModel


class ProductSummary(BaseModel):
    id: int
    sku: str
    name: str
    category: str
    price_cents: int
    stock: int
    is_active: bool


class ProductDetail(ProductSummary):
    description: str
    created_at: str


class ProductPage(BaseModel):
    count: int
    limit: int
    offset: int
    results: list[ProductSummary]


class CategoryOut(BaseModel):
    id: int
    slug: str
    name: str
    product_count: int


class CategoryList(BaseModel):
    count: int
    results: list[CategoryOut]


class OrderItemOut(BaseModel):
    product_id: int
    sku: str
    name: str
    qty: int
    unit_price_cents: int
    subtotal_cents: int


class OrderOut(BaseModel):
    id: int
    order_no: str
    customer_name: str
    created_at: str
    total_cents: int
    items: list[OrderItemOut]


class StatsSummary(BaseModel):
    product_count: int
    active_product_count: int
    low_stock_count: int
    order_count: int
    revenue_cents: int


class HealthOut(BaseModel):
    status: str
    db: str


class ErrorOut(BaseModel):
    error: str
    message: str