"""下单链路（经网关）与统计口径实时性；含「直插数据库」防写死检查。"""
import re

from conftest import http, http_raw, json_body, sql


def _stats(app):
    status, _, body = http("GET", app["edge"] + "/api/stats/summary")
    assert status == 200
    return json_body(body)


def _stock(app, pid):
    status, _, body = http("GET", app["edge"] + f"/api/products/{pid}")
    assert status == 200
    return json_body(body)["stock"]


def test_create_order_updates_stock_stats_and_db(app):
    before_stats = _stats(app)
    stock3 = _stock(app, 3)
    stock16 = _stock(app, 16)

    payload = {"customer_name": "API 校验买家", "items": [{"product_id": 3, "qty": 2}, {"product_id": 16, "qty": 3}]}
    status, _, body = http("POST", app["edge"] + "/api/orders", payload=payload)
    assert status == 201, body
    order = json_body(body)
    assert re.match(r"^SL-\d{8}-\d{4}$", order["order_no"])
    assert order["customer_name"] == "API 校验买家"
    assert order["total_cents"] == 2 * 4900 + 3 * 2500
    assert len(order["items"]) == 2
    sub = {it["product_id"]: it for it in order["items"]}
    assert sub[3]["qty"] == 2 and sub[3]["unit_price_cents"] == 4900 and sub[3]["subtotal_cents"] == 9800
    assert sub[16]["qty"] == 3 and sub[16]["subtotal_cents"] == 7500

    assert _stock(app, 3) == stock3 - 2
    assert _stock(app, 16) == stock16 - 3

    after_stats = _stats(app)
    assert after_stats["order_count"] == before_stats["order_count"] + 1
    assert after_stats["revenue_cents"] == before_stats["revenue_cents"] + 17300

    rows = sql(app["db"], "SELECT customer_name, order_no FROM orders WHERE id = %s", (order["id"],))
    assert rows == [("API 校验买家", order["order_no"])]
    items = sql(
        app["db"],
        "SELECT product_id, qty, unit_price_cents FROM order_items WHERE order_id = %s ORDER BY id",
        (order["id"],),
    )
    assert items == [(3, 2, 4900), (16, 3, 2500)]

    status, _, body = http("GET", app["edge"] + f"/api/orders/{order['id']}")
    assert status == 200
    assert json_body(body)["order_no"] == order["order_no"]


def test_order_validation_errors(app):
    base = app["edge"] + "/api/orders"
    cases = [
        ({"customer_name": "甲", "items": [{"product_id": 11, "qty": 99}]}, 409, "insufficient_stock"),
        ({"customer_name": "甲", "items": [{"product_id": 99999, "qty": 1}]}, 400, "unknown_product"),
        ({"customer_name": "甲", "items": [{"product_id": 18, "qty": 1}]}, 400, "product_inactive"),
        ({"customer_name": "甲", "items": [{"product_id": 1, "qty": 0}]}, 400, "invalid_qty"),
        ({"customer_name": "甲", "items": []}, 400, "invalid_items"),
        ({"customer_name": "  ", "items": [{"product_id": 1, "qty": 1}]}, 400, "invalid_customer_name"),
        (
            {"customer_name": "甲", "items": [{"product_id": 1, "qty": 1}, {"product_id": 1, "qty": 2}]},
            400,
            "duplicate_product",
        ),
    ]
    for payload, expected_status, code in cases:
        status, _, body = http("POST", base, payload=payload)
        assert status == expected_status, f"{payload} -> {status}"
        assert json_body(body)["error"] == code

    status, _, body = http_raw("POST", base, b"{not-json")
    assert status == 400 and json_body(body)["error"] == "invalid_json"

    status, _, body = http("GET", base + "/987654")
    assert status == 404 and json_body(body)["error"] == "not_found"


def test_stats_reflect_direct_db_insert(app):
    before = _stats(app)
    rows = sql(
        app["db"],
        "INSERT INTO products (sku, name, description, category_id, price_cents, stock, is_active) "
        "VALUES ('SL-ZZ9', '直插校验商品', 'verifier 直插', 1, 100, 1, TRUE) RETURNING id",
    )
    pid = rows[0][0]
    try:
        status, _, body = http("GET", app["edge"] + "/api/products?q=%E7%9B%B4%E6%8F%92")  # q=直插
        assert status == 200
        data = json_body(body)
        assert data["count"] == 1 and data["results"][0]["id"] == pid

        mid = _stats(app)
        assert mid["product_count"] == before["product_count"] + 1
        assert mid["active_product_count"] == before["active_product_count"] + 1
        assert mid["low_stock_count"] == before["low_stock_count"] + 1
    finally:
        sql(app["db"], "DELETE FROM products WHERE id = %s", (pid,))

    after = _stats(app)
    assert after == before