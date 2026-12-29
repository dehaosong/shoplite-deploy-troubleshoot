"""既有单测：ShopLite API 的公开契约（商品 / 订单 / 统计）。"""
import json


def get(client, path):
    resp = client.get(path)
    return resp.status_code, resp.json()


def test_products_lists_only_active(client):
    status, data = get(client, "/api/products")
    assert status == 200
    assert data["count"] == 2
    assert [p["id"] for p in data["results"]] == [1, 2]
    assert all(p["is_active"] is True for p in data["results"])


def test_products_filter_and_errors(client):
    status, data = get(client, "/api/products?q=耳机")
    assert status == 200 and data["count"] == 1 and data["results"][0]["sku"] == "SL-T01"

    status, data = get(client, "/api/products?category=office")
    assert status == 200 and data["count"] == 1

    status, data = get(client, "/api/products?category=not-exist")
    assert status == 400 and data["error"] == "unknown_category"

    status, data = get(client, "/api/products?limit=0")
    assert status == 400 and data["error"] == "invalid_limit"


def test_product_detail(client):
    status, data = get(client, "/api/products/1")
    assert status == 200
    assert data["sku"] == "SL-T01"
    assert data["description"] == "单测用"
    assert data["category"] == "audio"

    status, data = get(client, "/api/products/999")
    assert status == 404 and data["error"] == "not_found"


def test_create_order_decrements_stock_and_updates_stats(client):
    _, stats_before = get(client, "/api/stats/summary")
    _, product_before = get(client, "/api/products/1")

    resp = client.post(
        "/api/orders",
        json={"customer_name": "单元测试买家", "items": [{"product_id": 1, "qty": 3}]},
    )
    assert resp.status_code == 201
    order = resp.json()
    assert order["order_no"].startswith("SL-")
    assert order["total_cents"] == 3000
    assert order["items"][0]["qty"] == 3
    assert order["items"][0]["unit_price_cents"] == 1000

    _, product_after = get(client, "/api/products/1")
    assert product_after["stock"] == product_before["stock"] - 3

    _, stats_after = get(client, "/api/stats/summary")
    assert stats_after["order_count"] == stats_before["order_count"] + 1
    assert stats_after["revenue_cents"] == stats_before["revenue_cents"] + 3000

    _, fetched = get(client, f"/api/orders/{order['id']}")
    assert fetched["order_no"] == order["order_no"]


def test_order_validation_errors(client):
    resp = client.post("/api/orders", json={"customer_name": "甲", "items": [{"product_id": 2, "qty": 1}]})
    assert resp.status_code == 409 and resp.json()["error"] == "insufficient_stock"

    resp = client.post("/api/orders", json={"customer_name": "甲", "items": [{"product_id": 999, "qty": 1}]})
    assert resp.status_code == 400 and resp.json()["error"] == "unknown_product"

    resp = client.post("/api/orders", json={"customer_name": "甲", "items": [{"product_id": 1, "qty": 0}]})
    assert resp.status_code == 400 and resp.json()["error"] == "invalid_qty"

    resp = client.post("/api/orders", json={"customer_name": "   ", "items": [{"product_id": 1, "qty": 1}]})
    assert resp.status_code == 400 and resp.json()["error"] == "invalid_customer_name"

    resp = client.post("/api/orders", content=json.dumps([1, 2]).encode(), headers={"Content-Type": "application/json"})
    assert resp.status_code == 400 and resp.json()["error"] == "invalid_json"


def test_categories_and_health(client):
    status, data = get(client, "/api/categories")
    assert status == 200 and data["count"] == 2
    counts = {c["slug"]: c["product_count"] for c in data["results"]}
    assert counts == {"audio": 1, "office": 1}

    status, data = get(client, "/healthz")
    assert status == 200 and data["status"] == "ok"