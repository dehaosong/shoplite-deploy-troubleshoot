"""健康检查：数据库可达 200 / 不可达 503，且 5 秒内返回（直连 API 与经网关各验一次）。"""
import time

from conftest import http, json_body


def test_healthz_ok_via_edge(app):
    status, _, body = http("GET", app["edge"] + "/healthz")
    assert status == 200
    data = json_body(body)
    assert data["status"] == "ok"
    assert data["db"] == "ok"


def test_healthz_ok_direct_api(app):
    status, _, body = http("GET", app["api"] + "/healthz")
    assert status == 200
    assert json_body(body) == {"status": "ok", "db": "ok"}


def test_healthz_503_when_db_unreachable(degraded):
    started = time.time()
    status, _, body = http("GET", degraded["api"] + "/healthz", timeout=8)
    elapsed = time.time() - started

    assert status == 503, f"数据库不可达时 /healthz 应返回 503，实际 {status}"
    data = json_body(body)
    assert data["status"] == "degraded"
    assert data["db"] == "unreachable"
    assert elapsed < 5, f"/healthz 探活耗时应 < 5s，实际 {elapsed:.2f}s"


def test_healthz_503_via_edge_when_db_unreachable(degraded):
    status, _, body = http("GET", degraded["edge"] + "/healthz", timeout=8)
    assert status == 503
    assert json_body(body)["db"] == "unreachable"