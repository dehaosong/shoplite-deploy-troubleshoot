"""数据库迁移：空库一键建表（由 ops/boot.sh 触发）、alembic 处于 head、模型与迁移无漂移、种子数据齐全。"""
import subprocess

from conftest import sql


def _alembic(app, *args):
    proc = subprocess.run(
        ["python3", "-m", "alembic", "-c", "api/alembic.ini", *args],
        cwd=str(app["work"]),
        env=app["env"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def test_schema_tables_exist_in_postgres(app):
    rows = sql(
        app["db"],
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'",
    )
    tables = {r[0] for r in rows}
    assert {"categories", "products", "orders", "order_items", "alembic_version"} <= tables


def test_alembic_is_at_head(app):
    rc, out = _alembic(app, "current")
    assert rc == 0, out
    assert "(head)" in out, f"alembic 不在 head：{out}"
    rc, out = _alembic(app, "heads")
    assert rc == 0, out
    heads = [line for line in out.splitlines() if "(head)" in line]
    assert len(heads) == 1, f"应只有一个 head：{out}"


def test_alembic_upgrade_is_idempotent(app):
    rc, out = _alembic(app, "upgrade", "head")
    assert rc == 0, out
    rows = sql(app["db"], "SELECT count(*) FROM products")
    assert rows[0][0] == 18, "重复执行 upgrade head 不应重复写入种子数据"


def test_alembic_check_no_drift(app):
    rc, out = _alembic(app, "check")
    assert rc == 0, f"alembic check 失败（模型与迁移不一致）：{out}"
    assert "No new upgrade operations detected" in out, out


def test_seed_catalog_rows(app):
    cats = sql(app["db"], "SELECT slug, name FROM categories ORDER BY id")
    assert len(cats) == 6
    assert ("audio", "音频数码") in cats

    rows = sql(app["db"], "SELECT count(*) FROM products")
    assert rows[0][0] == 18

    row = sql(app["db"], "SELECT name, price_cents, is_active FROM products WHERE sku = 'SL-A01'")
    assert row == [("蓝牙降噪耳机 Pro", 39900, True)]

    row = sql(app["db"], "SELECT is_active FROM products WHERE sku = 'SL-F03'")
    assert row == [(False,)]