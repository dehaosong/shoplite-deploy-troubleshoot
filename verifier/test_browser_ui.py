"""真实浏览器（Playwright / Chromium）：首页渲染、搜索、分类过滤、下单与页面联动。"""
import re

from conftest import sql

CARDS = '[data-testid="product-card"]'
COUNT_CARDS_JS = "document.querySelectorAll('[data-testid=\"product-card\"]').length"


def _open(page, app):
    page.goto(app["edge"] + "/", wait_until="networkidle")
    page.wait_for_selector(CARDS, timeout=15000)


def test_homepage_renders_products(app, page):
    _open(page, app)
    assert page.locator(CARDS).count() == 17
    assert page.locator('[data-testid="error-banner"]').count() == 0
    assert "蓝牙降噪耳机 Pro" in page.locator(CARDS).first.inner_text()
    stats = page.locator('[data-testid="stats"]').inner_text()
    assert "在售商品 17" in stats and "低库存 3" in stats


def test_search_filters_cards(app, page):
    _open(page, app)
    page.fill('[data-testid="search-input"]', "蓝牙")
    page.wait_for_function(COUNT_CARDS_JS + " === 2", timeout=10000)
    names = page.locator(CARDS + " h3").all_inner_texts()
    assert sorted(names) == sorted(["蓝牙降噪耳机 Pro", "便携蓝牙音箱 Mini"])


def test_category_chip_filters_cards(app, page):
    _open(page, app)
    page.get_by_role("button", name=re.compile("办公文具")).click()
    page.wait_for_function(COUNT_CARDS_JS + " === 2", timeout=10000)
    skus = page.locator(CARDS + " .sku").all_inner_texts()
    assert sorted(skus) == ["SL-F01", "SL-F02"]


def test_place_order_in_browser(app, page):
    _open(page, app)
    page.fill('[data-testid="customer-name"]', "浏览器买家")
    card = page.locator(CARDS).first  # SL-A01 蓝牙降噪耳机 Pro
    assert "SL-A01" in card.inner_text()
    card.locator('[data-testid="qty-input"]').fill("2")
    card.locator('[data-testid="buy-button"]').click()
    page.wait_for_selector('[data-testid="order-result"]', timeout=15000)
    text = page.locator('[data-testid="order-result"]').inner_text()
    match = re.search(r"(SL-\d{8})-(\d{4})", text)
    assert match, f"下单结果里没有订单号：{text}"
    order_id = int(match.group(2))

    rows = sql(app["db"], "SELECT customer_name, order_no FROM orders WHERE id = %s", (order_id,))
    assert rows == [("浏览器买家", match.group(0))]
    items = sql(
        app["db"],
        "SELECT product_id, qty, unit_price_cents FROM order_items WHERE order_id = %s",
        (order_id,),
    )
    assert items == [(1, 2, 39900)]

    # 页面联动：库存 24 → 22，统计里订单变 1
    page.wait_for_function(
        "document.querySelector('[data-testid=\"product-card\"]').innerText.includes('库存 22')", timeout=10000
    )
    stats = page.locator('[data-testid="stats"]').inner_text()
    assert "订单 1" in stats

    # 刷新后仍然一致（真的落库了）
    page.reload(wait_until="networkidle")
    page.wait_for_selector(CARDS, timeout=15000)
    assert "库存 22" in page.locator(CARDS).first.inner_text()
    assert "订单 1" in page.locator('[data-testid="stats"]').inner_text()