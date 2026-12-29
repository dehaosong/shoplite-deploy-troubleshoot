"""边缘网关（nginx）静态资源：首页、JS/CSS 产物、SPA 路由回落、未知资源 404。"""
import re

from conftest import http

_JS_RE = re.compile(r'src="(/assets/[^"]+\.js)"')
_CSS_RE = re.compile(r'href="(/assets/[^"]+\.css)"')


def _get_index(app):
    status, headers, body = http("GET", app["edge"] + "/")
    return status, headers, body.decode("utf-8", errors="replace")


def test_index_page_served_via_edge(app):
    status, headers, html = _get_index(app)
    assert status == 200, f"网关首页应为 200，实际 {status}"
    ctype = (headers.get("Content-Type") or headers.get("content-type") or "").lower()
    assert "text/html" in ctype
    assert '<div id="root">' in html
    assert "ShopLite" in html
    assert _JS_RE.search(html), "index.html 里应引用 /assets/*.js 构建产物"


def test_js_bundle_served(app):
    _, _, html = _get_index(app)
    match = _JS_RE.search(html)
    assert match
    status, headers, body = http("GET", app["edge"] + match.group(1))
    assert status == 200
    ctype = (headers.get("Content-Type") or headers.get("content-type") or "").lower()
    assert "javascript" in ctype, f"JS 产物 Content-Type 应为 javascript，实际 {ctype}"
    assert len(body) > 50000, "JS bundle 太小，疑似返回了错误页"


def test_css_bundle_served(app):
    _, _, html = _get_index(app)
    match = _CSS_RE.search(html)
    assert match, "index.html 里应引用 /assets/*.css 构建产物"
    status, headers, body = http("GET", app["edge"] + match.group(1))
    assert status == 200
    ctype = (headers.get("Content-Type") or headers.get("content-type") or "").lower()
    assert "text/css" in ctype
    assert len(body) > 500


def test_spa_route_falls_back_to_index(app):
    status, headers, body = http("GET", app["edge"] + "/products/SL-A01")
    assert status == 200
    ctype = (headers.get("Content-Type") or headers.get("content-type") or "").lower()
    assert "text/html" in ctype
    assert '<div id="root">' in body.decode("utf-8", errors="replace")


def test_unknown_asset_returns_404(app):
    status, _, _ = http("GET", app["edge"] + "/assets/does-not-exist-123456.js")
    assert status == 404