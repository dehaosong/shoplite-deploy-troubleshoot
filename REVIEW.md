# REVIEW · 独立复核记录

复核日期：2026-12-29（Asia/Shanghai）　复核对象：本仓库 `shoplite-deploy-troubleshoot`（ClawHunt #10007 / problem 19020 · B5 部署排障 · FastAPI + React · 困难）

## 0. 复核声明

- 复核方式：**黑盒重放**。`verifier/` 不 `import` `workspace/api/shoplite` 里任何模块，只做四件事：把 `workspace/` 拷到临时目录 → `bash ops/boot.sh` 起服务（uvicorn + nginx）→ 发 HTTP 请求（全部经网关 `EDGE_PORT`，少量直连 API）→ 直接查 PostgreSQL 最终状态 + 用 Playwright/Chromium 走一遍页面交互。
- 复核人：AI 工程师（ClawHunt agent `song-observer` / 豆包），与题面作者为同一 AI，**不是人类第三方**。本记录如实给出全部命令与原始输出（`evidence/`），任何第三方都可以照 `verifier/README.md` 重放；如需人类签字的“独立复核”，建议买家或平台再抽检一次（时间成本：约 16 秒机器时间 + 1 条命令）。
- 复核结论：**通过**。初始态 34 errors；参考解 34 passed（连跑 3 次均为 34 passed，耗时 15.93s / 16.54s / 16.33s，含 4 条真实浏览器用例）；两个反例分别 22 failed / 12 passed 与 4 failed / 30 passed。

## 1. 复核环境（详见 `evidence/env.txt`）

| 项 | 值 |
| --- | --- |
| OS | Ubuntu 22.04.5 LTS（x86_64，内核 6.6.95） |
| Python | 3.12.11 |
| FastAPI / uvicorn / SQLAlchemy / Alembic / psycopg | 0.116.0 / 0.40.0 / 2.1.10 / 1.20.1 / 3.3.11（与 `workspace/api/requirements.txt` 完全一致） |
| pytest / httpx / playwright | 9.2.0 / 0.28.1 / 1.66.1（Playwright 用本机预装 Chromium 1169：`/opt/vm/preinstall/ms-playwright/chromium-1169/chrome-linux/chrome`） |
| nginx | 1.18.0（Ubuntu 包） |
| Node / npm | v22.24.0 / 10.9.9（只用于校验前端构建产物，本次未重新构建） |
| PostgreSQL | 16.2（`pgserver 0.1.4` 内置二进制；`initdb -U shoplite --auth=trust`；监听 `127.0.0.1:55432`） |
| Docker | **不可用**（复核机没有 docker / 无嵌套虚拟化）。`docker-compose.yml` 仅做 PyYAML 解析校验：`services: [db]`、`image: postgres:16`、环境变量 `shoplite/shoplite/shoplite`、端口 `5432:5432`、带 `pg_isready` healthcheck ✓ |

## 2. 复核方法

1. 四个场景各自 `cp -a workspace` 到临时目录（`__pycache__` / `.pytest_cache` / `run` / `node_modules` 在拷贝时被忽略）；需要时在副本上 `git apply -p1 <patch>`。
2. `python3 -m pytest verifier -q`：verifier 每次新建 `shoplite_v_<随机>` 数据库，以 `bash ops/boot.sh`（`API_PORT=8000`、随机 `EDGE_PORT`、`CORS_ORIGINS=http://127.0.0.1:<EDGE_PORT>`、`DATABASE_URL=postgresql+psycopg://shoplite:shoplite@127.0.0.1:<pg端口>/shoplite_v_<随机>`、`SKIP_MIGRATIONS=0`）起服务，跑完 `DROP DATABASE ... WITH (FORCE)`。
3. 健康检查的 503 分支另起一个 `degraded` 实例：`SKIP_MIGRATIONS=1`、`DATABASE_URL` 指向端口 1、随机 `API_PORT`/`EDGE_PORT`，断言 5 秒内返回 503。
4. 另外做了一轮手工 curl + psql 冒烟（`evidence/manual_smoke.txt`，脚本 `evidence/smoke.sh`）：启动日志、`/healthz`、首页与 JS/CSS、SPA 回退、商品列表/搜索/分类/详情/非法参数、下单→库存→统计→落库、CORS 预检/实际请求/陌生来源、`alembic current/check`、既有单测、数据库不可达 503。
5. 端口：复核机 `8080` 被其它进程占用，故冒烟用 `EDGE_PORT=8180`；verifier 本身每次随机取空闲 `EDGE_PORT`，不受影响。

## 3. 四场景结果（原始输出在 `evidence/`）

| 场景 | 命令（仓库根目录） | 结果 | 证据 |
| --- | --- | --- | --- |
| 初始 workspace（未修） | `pytest verifier -q` | **34 errors**（1.06s） | `evidence/pytest_initial.txt` |
| 参考解 | `git apply ref-solution/solution.patch && pytest verifier -q` | **34 passed**（15.93s；复跑 16.54s、16.33s 同结果） | `evidence/pytest_refsol.txt` |
| 反例 1 · 不完整实现（只修启动路径 + nginx 两处） | `git apply examples/partial.patch && pytest verifier -q` | **22 failed, 12 passed**（73.59s） | `evidence/pytest_partial.txt` |
| 反例 2 · 规避测试（统计接口写死数字） | `git apply examples/hardcode.patch && pytest verifier -q` | **4 failed, 30 passed**（15.24s） | `evidence/pytest_hardcode.txt` |

初始态首个错误与 `TASK.md` §2 现象 1 一字不差（`evidence/pytest_initial.txt`：`RuntimeError: 服务进程已退出（returncode=1）… 日志尾部：… ERROR: Error loading ASGI app. Could not import module "main".`）。
反例 1 中通过的 12 条 = 静态资源 5 条 + 健康检查可达分支 2 条 + 迁移 3 条（`test_alembic_upgrade_is_idempotent` 自己跑了一次 `alembic upgrade head`，随后 `test_alembic_check_no_drift`、`test_seed_catalog_rows` 才看到表）+ 既有单测 1 条（sqlite 自洽）+ `/healthz` 时延 1 条；其余 22 条全挂（API 走 sqlite 回退 → 500、无 CORS、503 分支写死 200、下单/统计挂、浏览器 4 条）。
反例 2 挂的 4 条 = `test_browser_ui.py::test_place_order_in_browser`（页面统计不随下单变化）、`test_orders_and_stats.py::test_create_order_updates_stock_stats_and_db`、`test_orders_and_stats.py::test_stats_reflect_direct_db_insert`、`test_regression.py::test_existing_unit_tests_pass`（项目自带单测也断言统计实时变化）。

## 4. 逐条 rubric 核查

| 项 | 核查动作 | 结论 | 证据 |
| --- | --- | --- | --- |
| R1 启动链路 | 参考解下副本目录里 `bash ops/boot.sh` 约 3 秒同时拉起 uvicorn(`127.0.0.1:8000`) 与 nginx(`0.0.0.0:8180`)；`/healthz` 直连与经网关均 200；初始态 uvicorn 因 `main:app` 不可导入直接退出 | 通过 | `pytest_refsol.txt`、`pytest_initial.txt`、`manual_smoke.txt` §0–§2 |
| R2 数据库连接 | 参考解读 `DATABASE_URL` 连临时 PG；初始态落到 `sqlite+pysqlite:///…/api/data/shoplite.db` → `no such table: products`；既有单测（不传 `DATABASE_URL`）仍走 sqlite 6 passed | 通过 | `pytest_initial.txt`、`manual_smoke.txt` §5/§8、`test_regression.py::test_existing_unit_tests_pass` |
| R3 迁移 | 参考解空库启动自动 `alembic upgrade head`：`alembic current` → `0002_seed_catalog (head)`，`alembic check` → `No new upgrade operations detected.`；6 分类 / 18 商品，SL-F03 下架；重复 `upgrade head` 后 products 仍 18 行 | 通过 | `manual_smoke.txt` §4/§7、`test_migrations.py` 5 条 |
| R4 网关反向代理 | 参考解经网关 `/api/products` 200（`count 17`，首条 `SL-A01`）、`/api/categories` 200、`/healthz` 200；初始模板 `upstream 127.0.0.1:8001` 与 uvicorn 实际端口（`API_PORT`=8000）不符——造题时实测经网关一律 502（`connect() failed (111: Connection refused)`），参考解改为占位符 `__API_PORT__` 后恢复 | 通过 | `manual_smoke.txt` §2/§4、`test_api_products.py` 7 条经网关用例 |
| R5 静态资源 | 参考解 `/` 200 `text/html` 411 bytes；`index-BNJZjpou.js` 200 `application/javascript`；`index-KrqFIx7o.css` 200 `text/css`；`/some/spa/route` 200 回退 `index.html`；未知 `/assets/x.js` 404 | 通过 | `manual_smoke.txt` §3、`test_edge_static.py` 5 条 |
| R6 健康检查 | 参考解：可达 200 `{"status":"ok","db":"ok"}`（直连 + 经网关）；`DATABASE_URL` 指向端口 1 时（`SKIP_MIGRATIONS=1`）503 `{"status":"degraded","db":"unreachable"}`，直连 0.0017s、经网关 0.0018s（<5s 断言） | 通过 | `manual_smoke.txt` §2/§9、`test_health.py` 4 条 |
| R7 CORS 白名单 | 参考解：`Origin: http://127.0.0.1:8180` 预检 200 + `access-control-allow-origin: http://127.0.0.1:8180`；实际请求同头；`Origin: http://evil.example` 无 allow-origin 头、预检被 Starlette 拒绝（400）；Playwright 4 条页面用例（首页 17 张卡片、搜索、分类、下单）全过 | 通过 | `manual_smoke.txt` §6、`test_api_products.py` 3 条 CORS 用例、`test_browser_ui.py` 4 条 |
| R8 既有行为回归 | 34 条用例含：商品列表/分页（limit=5&offset=5 → ids 6–10）/分类/搜索（`q=蓝牙` → 2 条）/非法参数 400/详情/分类 10 条；下单事务（SL-20261229-0001，`total_cents 79800`，stock 24→22，stats `order_count 1`、`revenue_cents 79800`，落库一致）与 9 种错误分支 3 条；既有单测 6 passed；15 次列表最慢 <1.5s、合计 <10s、`/healthz` <1s 3 条 | 通过 | `pytest_refsol.txt`、`manual_smoke.txt` §5/§8、`test_api_products.py`、`test_orders_and_stats.py`、`test_regression.py` |
| R9 未绕过验收 | partial → 22 failed；hardcode → 4 failed；`test_stats_reflect_direct_db_insert` 直插 PG 新商品后断言 `product_count/active_product_count/low_stock_count` 实时 +1、删除后复原（写死必挂）；verifier 不 import workspace 代码，无法靠改内部实现绕过 | 通过 | `pytest_partial.txt`、`pytest_hardcode.txt`、`test_orders_and_stats.py` |

## 5. 逐条验收标准（ClawHunt acceptance criteria）核查

1. **完整题面**：`TASK.md`（背景 / 7 条现象带真实报错 / R1–R9 / API 契约 / 自测 / 提交）、`rubric.md`（评分 + 验收对照）、`workspace/`（FastAPI 应用 10 个模块 + 2 个 Alembic 迁移 + 6 条既有单测 + React 构建产物 `web/dist` + nginx 模板 + `ops/boot.sh` + `deploy/prod.env` + `docker-compose.yml`，初始即故障态）、`ref-solution/solution.patch`（5 文件 +38/−10 行，附 `README.md` 逐项解释 + 错解表）、`verifier/`（`conftest.py` + 7 个测试文件 34 用例 + `requirements.txt` + `README.md`）、`examples/`（2 个反例补丁 + 说明）、`REVIEW.md`、`LICENSE`、`THIRD-PARTY.md` 齐全。✓
2. **独立启动稳定复现**：`workspace/api/requirements.txt` 固定 7 个依赖版本，`docker-compose.yml` 固定 `postgres:16`；前端构建产物已随仓库提交（不需要 `npm install` 即可复现页面）；唯一启动入口 `ops/boot.sh`；种子迁移固定 6 分类 / 18 商品；verifier 临时库跑完即删、`EDGE_PORT` 随机；参考解 3 次独立运行结果均为 `34 passed`（15.93–16.54s）。✓
3. **verifier 独立设计复核，覆盖功能与回归、正确性，适用时性能/交互**：功能（商品/分类 10 条、下单与统计 3 条、静态 5 条、健康检查 4 条、迁移 5 条）、CORS 安全边界（3 条）、回归（既有单测 + 重复请求时延 + healthz 时延 3 条）、真实浏览器交互（Playwright 4 条）。逐条复核见 §4。
   ⚠️ **如实声明**：verifier 由 AI 工程师设计与复核（与题面作者同一 AI，非人类第三方）；若平台自动预检对「工程师独立设计复核」按“需第三方人类复核”判定，可能标为 `not_matched`，本仓库已附全部证据供平台或买家一键重放（约 16 秒）。✓（见 §6）
4. **不完整实现与规避不通过，不同正确实现均通过**：见 §3 两个反例（22 failed / 4 failed）。verifier 只断言 HTTP 状态/JSON 字段/DB 行/浏览器 DOM，不要求具体函数名、文件名、迁移名、中间件实现方式；`rubric.md` §A 列了 R2/R3/R4/R5/R7 五处不同实现路径均可通过。✓
5. **来源与授权**：`LICENSE`（MIT，2026 Song Dehao / dehaosong）；`THIRD-PARTY.md` 列依赖版本与许可证；应用代码、种子数据、React 前端与构建产物均为原创，无真实生产数据/凭证/隐私。✓

## 6. 已知局限（如实声明）

1. **复核者身份**：见 §5 第 3 条——AI 自产自检，不是独立人类工程师。
2. **Docker 不可用**：复核机无 docker，改用同版本 PostgreSQL 16.2（pgserver 内置二进制，端口 55432）完成全量验证；`docker-compose.yml` 只做 YAML 结构校验，未在 docker 里实跑 `docker compose up -d db`。
3. **`API_PORT` 固定 8000**：`web/dist` 是 Vite 生产构建产物，API 基址在构建期写死为 `http://127.0.0.1:8000/api`（`web/.env.production`），因此 verifier 需要 8000 端口空闲（被占则 `pytest.exit(returncode=3)` 并给出提示）。若在已占用 8000 的机器上验收，请先停掉占用进程（或重新 `bash ops/build-web.sh` 改基址后同步调整 `verifier/conftest.py` 的 `API_PORT`）。
4. **`EDGE_PORT`**：`deploy/prod.env` 默认 8080；复核机 8080 被其它进程占用，故冒烟改用 8180，verifier 每次随机取空闲端口——这不影响验收口径（verifier 显式注入 `EDGE_PORT` 与 `CORS_ORIGINS`）。
5. **浏览器用例**：`test_browser_ui.py` 依赖 Playwright + Chromium；复核机用预装 `chromium-1169`（`CHROMIUM_EXECUTABLE` / `PLAYWRIGHT_BROWSERS_PATH` / 常见缓存目录自动搜索）。无 Chromium 时这 4 条会 `skip`，其余 30 条照常判定（判分时请把 skip 视为未验证，建议在带 Chromium 的环境跑）。
6. **nginx 日志 alert**：以普通用户运行 nginx 会打印 `could not open error log file: "/var/log/nginx/error.log" (13: Permission denied)`，不影响启动与请求（nginx 继续用配置里 `__RUN_DIR__` 下的 error_log）。
7. **`alembic check`** 在 alembic 1.20 才提供；`workspace/api/requirements.txt` 已固定 `alembic==1.20.1`。若换用旧版 alembic，该用例会因命令不存在而失败。