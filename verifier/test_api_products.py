"""商品 / 分类接口（全部经边缘网关访问，验证 nginx 反代 + API 契约）。"""
from conftest import http, json_body, header


def test_products_list_via_edge(app):
    status, _, body = http("GET", app["edge"] + "/api/products")
    assert status == 200
    data = json_body(body)
    assert data["count"] == 17
    assert data["limit"] == 20 and data["offset"] == 0
    results = data["results"]
    assert len(results) == 17
    ids = [p["id"] for p in results]
    assert ids == sorted(ids)
    assert 18 not in ids  # 下架商品不出现在列表
    assert set(results[0]) >= {"id", "sku", "name", "category", "price_cents", "stock", "is_active"}
    assert results[0]["sku"] == "SL-A01"
    assert results[0]["name"] == "蓝牙降噪耳机 Pro"
    assert results[0]["price_cents"] == 39900
    assert results[0]["category"] == "audio"


def test_products_pagination_via_edge(app):
    status, _, body = http("GET", app["edge"] + "/api/products?limit=5&offset=5")
    assert status == 200
    data = json_body(body)
    assert data["count"] == 17
    assert data["limit"] == 5 and data["offset"] == 5
    assert [p["id"] for p in data["results"]] == [6, 7, 8, 9, 10]


def test_products_filter_by_category(app):
    status, _, body = http("GET", app["edge"] + "/api/products?category=audio")
    assert status == 200
    data = json_body(body)
    assert data["count"] == 3
    assert all(p["category"] == "audio" for p in data["results"])

    status, _, body = http("GET", app["edge"] + "/api/products?category=office")
    assert status == 200
    data = json_body(body)
    assert data["count"] == 2  # office 有 3 个商品，其中 1 个已下架


def test_products_search_q(app):
    status, _, body = http("GET", app["edge"] + "/api/products?q=%E8%93%9D%E7%89%99")  # q=蓝牙
    assert status == 200
    data = json_body(body)
    assert data["count"] == 2
    assert {p["sku"] for p in data["results"]} == {"SL-A01", "SL-A02"}


def test_products_invalid_params(app):
    cases = [
        ("/api/products?limit=0", "invalid_limit"),
        ("/api/products?limit=abc", "invalid_limit"),
        ("/api/products?limit=101", "invalid_limit"),
        ("/api/products?offset=-1", "invalid_offset"),
        ("/api/products?category=not-exist", "unknown_category"),
    ]
    for path, code in cases:
        status, _, body = http("GET", app["edge"] + path)
        assert status == 400, f"{path} 应该返回 400，实际 {status}"
        data = json_body(body)
        assert data["error"] == code
        assert isinstance(data["message"], str) and data["message"]


def test_product_detail_via_edge(app):
    status, _, body = http("GET", app["edge"] + "/api/products/1")
    assert status == 200
    data = json_body(body)
    assert data["sku"] == "SL-A01"
    assert data["description"]
    assert data["category"] == "audio"
    assert isinstance(data["created_at"], str)

    status, _, body = http("GET", app["edge"] + "/api/products/18")
    assert status == 200
    assert json_body(body)["is_active"] is False

    status, _, body = http("GET", app["edge"] + "/api/products/99999")
    assert status == 404
    assert json_body(body)["error"] == "not_found"


def test_categories_via_edge(app):
    status, _, body = http("GET", app["edge"] + "/api/categories")
    assert status == 200
    data = json_body(body)
    assert data["count"] == 6
    counts = {c["slug"]: c["product_count"] for c in data["results"]}
    assert counts == {"audio": 3, "phone": 3, "home": 3, "kitchen": 3, "outdoor": 3, "office": 2}


def test_cors_preflight_allows_edge_origin(app):
    origin = f"http://127.0.0.1:{app['edge_port']}"
    status, headers, _ = http(
        "OPTIONS",
        app["api"] + "/api/orders",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert status in (200, 204), f"预检应放行白名单来源，实际 {status}"
    assert header(headers, "access-control-allow-origin") == origin


def test_cors_actual_request_has_allow_origin(app):
    origin = f"http://127.0.0.1:{app['edge_port']}"
    status, headers, _ = http("GET", app["api"] + "/api/products", headers={"Origin": origin})
    assert status == 200
    assert header(headers, "access-control-allow-origin") == origin


def test_cors_rejects_unknown_origin(app):
    status, headers, _ = http(
        "OPTIONS",
        app["api"] + "/api/orders",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert header(headers, "access-control-allow-origin") in (None, ""), "非白名单来源不能被放行"
    assert status in (200, 400, 403)