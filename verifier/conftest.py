"""ShopLite v2.3 部署排障 · verifier 公共夹具。

验证方式全部是「公开行为」：
  * 按生产方式启动服务：`bash ops/boot.sh`（加载 deploy/prod.env → 起 uvicorn + nginx）
  * 发 HTTP 请求（全部走边缘网关 EDGE_PORT，另有少量直连 API 的检查）
  * 直接查 PostgreSQL 里的最终状态
  * 用真实浏览器（Playwright/Chromium）走页面交互
因此 verifier 不 import workspace 里的任何应用代码，也不绑定具体实现写法。

需要的外部环境（默认值对应 workspace/docker-compose.yml 的 db 服务）：
  POSTGRES_HOST=127.0.0.1  POSTGRES_PORT=5432  POSTGRES_USER=shoplite  POSTGRES_PASSWORD=shoplite

端口约定：
  API_PORT 固定为 8000 —— 前端构建产物（web/dist）里编译期写死了 http://127.0.0.1:8000/api；
  EDGE_PORT 每次运行随机取一个空闲端口，并通过环境变量 CORS_ORIGINS 告诉 API 允许该来源。
"""
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import psycopg
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_SRC = REPO_ROOT / "workspace"

PG_HOST = os.environ.get("POSTGRES_HOST", "127.0.0.1")
PG_PORT = int(os.environ.get("POSTGRES_PORT", "5432"))
PG_USER = os.environ.get("POSTGRES_USER", "shoplite")
PG_PASSWORD = os.environ.get("POSTGRES_PASSWORD", "shoplite")

API_PORT = 8000

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".git", "node_modules", "run")

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# --------------------------------------------------------------------------- #
# HTTP / port helpers
# --------------------------------------------------------------------------- #
def http(method, url, payload=None, headers=None, timeout=10):
    """返回 (status_code, headers_dict, body_bytes)；4xx/5xx 不抛异常。"""
    hdrs = dict(headers or {})
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def http_raw(method, url, data_bytes, headers=None, timeout=10):
    """发送原始字节请求体（用于构造非法 JSON）。"""
    hdrs = dict(headers or {})
    hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data_bytes, method=method, headers=hdrs)
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def json_body(body_bytes):
    return json.loads(body_bytes.decode("utf-8"))


def header(headers, name):
    """大小写不敏感地取响应头。"""
    for k, v in headers.items():
        if k.lower() == name.lower():
            return v
    return None


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def port_is_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def wait_for_port(port, proc, log_path, timeout=60.0):
    """等待端口可连接；进程提前退出则带着日志尾部报错，便于定位。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(
                f"服务进程在端口 {port} 就绪前退出（returncode={proc.returncode}）。日志尾部：\n" + _tail(log_path)
            )
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.25)
    raise RuntimeError(f"等待端口 {port} 超时（{timeout:.0f}s）。日志尾部：\n" + _tail(log_path))


def _tail(path, n_lines=120):
    try:
        lines = Path(path).read_text(errors="replace").splitlines()
    except OSError:
        return "(no log)"
    return "\n".join(lines[-n_lines:])


def stop_process(proc):
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), 15)
    except (ProcessLookupError, PermissionError):
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), 9)
        except (ProcessLookupError, PermissionError):
            proc.kill()


# --------------------------------------------------------------------------- #
# Database helpers
# --------------------------------------------------------------------------- #
def _admin_conn():
    return psycopg.connect(
        host=PG_HOST, port=PG_PORT, user=PG_USER, password=PG_PASSWORD, dbname="postgres", autocommit=True
    )


def create_database():
    name = "shoplite_v_" + uuid.uuid4().hex[:10]
    with _admin_conn() as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    return name


def drop_database(name):
    try:
        with _admin_conn() as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    except Exception:  # 清理失败不影响测试结论
        pass


def sql(dbname, query, params=None):
    """直接查 PostgreSQL，返回所有行（tuple 列表）。"""
    with psycopg.connect(
        host=PG_HOST, port=PG_PORT, user=PG_USER, password=PG_PASSWORD, dbname=dbname, autocommit=True
    ) as conn:
        cur = conn.execute(query, params or ())
        if cur.description is None:  # INSERT/UPDATE/DELETE 没有结果集
            return []
        return cur.fetchall()


def database_url(dbname, port=None):
    return f"postgresql+psycopg://{PG_USER}:{PG_PASSWORD}@{PG_HOST}:{port or PG_PORT}/{dbname}"


# --------------------------------------------------------------------------- #
# App launchers
# --------------------------------------------------------------------------- #
def app_env(dbname, edge_port, **overrides):
    """模拟生产部署：环境变量由部署者注入，deploy/prod.env 只提供缺省值。"""
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "LANG": "C.UTF-8",
        "PYTHONUNBUFFERED": "1",
        "DATABASE_URL": database_url(dbname),
        "API_PORT": str(API_PORT),
        "EDGE_PORT": str(edge_port),
        "CORS_ORIGINS": f"http://127.0.0.1:{edge_port}",
        "SKIP_MIGRATIONS": "0",
    }
    env.update({k: str(v) for k, v in overrides.items()})
    return env


def copy_workspace(dest_parent, name="workspace"):
    dest = Path(dest_parent) / name
    shutil.copytree(WORKSPACE_SRC, dest, ignore=IGNORE)
    return dest


def launch_boot(work_dir, env, log_path):
    log_file = open(log_path, "wb")
    proc = subprocess.Popen(
        ["bash", "ops/boot.sh"],
        cwd=str(work_dir),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    proc._log_file = log_file  # 防止被 GC 提前关闭
    return proc


def wait_http(url, proc, log_path, timeout=40.0, ok=None):
    """等 HTTP 开始返回可接受的状态码：ok=None 表示「有任何 HTTP 响应」即可，否则要求 ok(status) 为真。"""
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(
                f"服务进程已退出（returncode={proc.returncode}），{url} 无响应。日志尾部：\n" + _tail(log_path)
            )
        try:
            status, _, _ = http("GET", url, timeout=3)
            last = f"HTTP {status}"
            if ok is None or ok(status):
                return status
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(0.3)
    raise RuntimeError(f"{url} 未在 {timeout:.0f}s 内就绪（最后：{last}）。日志尾部：\n" + _tail(log_path))


# --------------------------------------------------------------------------- #
# Session fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def app(tmp_path_factory):
    """主实例：workspace 当前状态 + ops/boot.sh，连一个全新数据库，网关在随机端口。"""
    if not port_is_free(API_PORT):
        pytest.exit(
            f"端口 {API_PORT} 被占用：前端构建产物把 API 基址写死为 http://127.0.0.1:8000，verifier 需要 8000 空闲。",
            returncode=3,
        )
    tmp = tmp_path_factory.mktemp("shoplite_app")
    work = copy_workspace(tmp)
    dbname = create_database()
    edge_port = free_port()
    log_path = tmp / "boot.log"
    env = app_env(dbname, edge_port)
    proc = launch_boot(work, env, log_path)
    handle = {
        "edge": f"http://127.0.0.1:{edge_port}",
        "api": f"http://127.0.0.1:{API_PORT}",
        "edge_port": edge_port,
        "api_port": API_PORT,
        "work": work,
        "db": dbname,
        "log": log_path,
        "proc": proc,
        "env": env,
    }
    try:
        wait_for_port(edge_port, proc, log_path, timeout=90.0)
        wait_http(handle["api"] + "/healthz", proc, log_path, timeout=30.0)   # 等 uvicorn 真正能处理请求
        wait_http(handle["edge"] + "/healthz", proc, log_path, timeout=20.0, ok=lambda s: s != 502)  # 等反代打通
        yield handle
    finally:
        stop_process(proc)
        drop_database(dbname)


@pytest.fixture(scope="session")
def degraded(tmp_path_factory):
    """次要实例：数据库不可达（端口 1），SKIP_MIGRATIONS=1 直接起服务，用来验 /healthz 的 503 分支。"""
    tmp = tmp_path_factory.mktemp("shoplite_degraded")
    work = copy_workspace(tmp)
    api_port = free_port()
    edge_port = free_port()
    log_path = tmp / "boot_degraded.log"
    env = app_env("shoplite", edge_port, DATABASE_URL=database_url("shoplite", port=1), API_PORT=api_port,
                  SKIP_MIGRATIONS="1")
    proc = launch_boot(work, env, log_path)
    handle = {
        "edge": f"http://127.0.0.1:{edge_port}",
        "api": f"http://127.0.0.1:{api_port}",
        "log": log_path,
        "proc": proc,
    }
    try:
        wait_for_port(api_port, proc, log_path, timeout=60.0)
        wait_http(handle["api"] + "/healthz", proc, log_path, timeout=30.0)
        yield handle
    finally:
        stop_process(proc)


@pytest.fixture(scope="session")
def db(app):
    return app["db"]


# --------------------------------------------------------------------------- #
# Browser (Playwright) helpers
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def chromium_executable():
    exe = os.environ.get("CHROMIUM_EXECUTABLE")
    if exe and Path(exe).exists():
        return exe
    roots = [
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or "",
        str(Path.home() / ".cache" / "ms-playwright"),
        "/opt/vm/preinstall/ms-playwright",
    ]
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for pattern in ("chromium-*/chrome-linux/chrome", "chromium_headless_shell-*/chrome-linux/headless_shell"):
            found = sorted(glob.glob(os.path.join(root, pattern)))
            if found:
                return found[-1]
    return None


@pytest.fixture(scope="session")
def browser(chromium_executable):
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"未安装 playwright：{exc}")
    pw = sync_playwright().start()
    launch_kwargs = {"headless": True, "args": ["--no-sandbox"]}
    if chromium_executable:
        launch_kwargs["executable_path"] = chromium_executable
    try:
        browser = pw.chromium.launch(**launch_kwargs)
    except Exception as exc:  # noqa: BLE001
        pw.stop()
        pytest.skip(f"没有可用的 Chromium（可设 CHROMIUM_EXECUTABLE 指定路径）：{exc}")
    try:
        yield browser
    finally:
        browser.close()
        pw.stop()


@pytest.fixture()
def page(browser):
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    try:
        yield page
    finally:
        context.close()


def pytest_report_header(config):
    return (
        f"shoplite verifier: POSTGRES_HOST={PG_HOST} POSTGRES_PORT={PG_PORT} POSTGRES_USER={PG_USER} "
        f"| API_PORT={API_PORT} | workspace={WORKSPACE_SRC}"
    )