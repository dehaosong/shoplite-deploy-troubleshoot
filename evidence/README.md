# evidence · 复核证据索引

所有证据均在 2026-12-29（Asia/Shanghai）由 `verifier/` 实际运行产生，可按下表命令重放（需先按 `verifier/README.md` 准备好 PostgreSQL 16、nginx、依赖，并把 `POSTGRES_HOST/PORT/USER/PASSWORD` 指到你的库；复核机用 pgserver@55432，因为无 Docker）。

| 文件 | 场景 | 怎么复现（仓库根目录） | 结果 |
| --- | --- | --- | --- |
| `pytest_initial.txt` | 初始 `workspace/`（未修复） | `pytest verifier -q` | **34 errors**（1.06s）；首个错误 = `RuntimeError: 服务进程已退出（returncode=1）… ERROR: Error loading ASGI app. Could not import module "main".`（对应 `TASK.md` §2 现象 1） |
| `pytest_refsol.txt` | 参考解 | `git apply ref-solution/solution.patch && pytest verifier -q` | **34 passed**（15.93s）；复跑两次 16.54s、16.33s 同结果（含 4 条 Playwright 浏览器用例） |
| `pytest_partial.txt` | 反例 1：只修启动路径 + nginx 两处 | `git apply examples/partial.patch && pytest verifier -q` | **22 failed, 12 passed**（73.59s） |
| `pytest_hardcode.txt` | 反例 2：统计接口写死数字 | `git apply examples/hardcode.patch && pytest verifier -q` | **4 failed, 30 passed**（15.24s）；`test_browser_ui.py::test_place_order_in_browser`、`test_orders_and_stats.py::test_create_order_updates_stock_stats_and_db`、`test_orders_and_stats.py::test_stats_reflect_direct_db_insert`、`test_regression.py::test_existing_unit_tests_pass` 挂 |
| `manual_smoke.txt` | 参考解下的手工 curl + psql 冒烟 | `git apply ref-solution/solution.patch && bash evidence/smoke.sh "$PWD"`（脚本里 `PGBIN` 按本机调整） | 启动日志 `/healthz` 200；`/` 200 `text/html` 411B、JS `application/javascript`、CSS `text/css`、SPA 路由回退 200；`/api/products?limit=3` → count 17；`q=蓝牙` → 2（SL-A01/SL-A02）；`/api/categories` 6 分类；`limit=0` → 400 `invalid_limit`；下单 `SL-20261229-0001` ¥798.00、stock 24→22、stats `order_count 1 / revenue_cents 79800`、落库一致；CORS 预检/实际请求带 `access-control-allow-origin`、陌生来源无该头；`alembic current` → `0002_seed_catalog (head)`、`alembic check` → `No new upgrade operations detected.`；既有单测 6 passed；停库 `/healthz` 503（0.0017s / 经网关 0.0018s） |
| `smoke.sh` | 冒烟脚本（上表的可执行版本） | 同上 | - |
| `env.txt` | 复核环境版本 | - | Ubuntu 22.04.5 / Python 3.12.11 / nginx 1.18.0 / PostgreSQL 16.2 / Playwright 1.66.1 + Chromium 1169 / 无 Docker |
| `sha256sums.txt` | 关键文件校验和 | `sha256sum -c evidence/sha256sums.txt`（在仓库根目录） | - |

> 说明：4 份 pytest 输出都是一次会话内的完整 stdout+stderr（`-q`，含失败摘要；`pytest_initial.txt` 因 34 条 error 的夹具栈较长约 90KB）。verifier 每次新建临时库 `shoplite_v_<随机>` 并在结束时 `DROP ... WITH (FORCE)`，不会污染 `shoplite` 库。