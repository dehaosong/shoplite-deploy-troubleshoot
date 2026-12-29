"""回归与稳定性：既有单测通过；接口在重复请求下稳定、延迟可控；/healthz 快速返回。"""
import os
import subprocess
import time

from conftest import http


def test_existing_unit_tests_pass(app):
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "LANG": "C.UTF-8",
        "PYTHONUNBUFFERED": "1",
    }
    proc = subprocess.run(
        ["python3", "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
        cwd=str(app["work"] / "api"),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


def test_api_responsive_under_repeat(app):
    timings = []
    for _ in range(15):
        start = time.time()
        status, _, _ = http("GET", app["edge"] + "/api/products")
        timings.append(time.time() - start)
        assert status == 200
    assert max(timings) < 1.5, f"单次列表请求最慢 {max(timings):.2f}s（应 < 1.5s）"
    assert sum(timings) < 10, f"15 次列表请求共 {sum(timings):.2f}s（应 < 10s）"


def test_healthz_fast(app):
    start = time.time()
    status, _, _ = http("GET", app["edge"] + "/healthz")
    elapsed = time.time() - start
    assert status == 200 and elapsed < 1.0, f"/healthz 应 < 1s，实际 {elapsed:.2f}s"