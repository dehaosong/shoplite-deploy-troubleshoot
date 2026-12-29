# rubric · ShopLite v2.3 全栈上线排障

## A. 解题评分（满分 100，≥ 90 且 R1 / R3 / R6 / R7 必须通过才算通过）

| 项 | 分值 | 通过标准 | 对应 verifier 用例 |
| --- | --- | --- | --- |
| R1 启动链路 | 10 | 任意目录 `bash ops/boot.sh` 能起 uvicorn（`127.0.0.1:$API_PORT`）与 nginx（`0.0.0.0:$EDGE_PORT`），加载 `deploy/prod.env` 且调用方环境变量优先，uvicorn 加载到真实 `app` | `app` 夹具成功（全部用例前置）+ `test_health.py::test_healthz_ok_direct_api`、`test_edge_static.py::test_index_page_served_via_edge` |
| R2 数据库连接 | 10 | API 读 `DATABASE_URL` 连 PostgreSQL；不设时仍回退 sqlite（既有单测通过） | `test_migrations.py::test_seed_catalog_rows`、`test_api_products.py::test_products_list_via_edge`（经网关读 PG）+ `test_regression.py::test_existing_unit_tests_pass` |
| R3 迁移 | 14 | `ops/boot.sh` 空库自动 `alembic upgrade head`（6 分类 / 18 商品落库，SL-F03 下架）；`SKIP_MIGRATIONS=1` 跳过；重复升级幂等；`alembic check` 无漂移；唯一 head `0002_seed_catalog` | `test_migrations.py` 5 条：`test_schema_tables_exist_in_postgres`、`test_alembic_is_at_head`、`test_alembic_upgrade_is_idempotent`、`test_alembic_check_no_drift`、`test_seed_catalog_rows` |
| R4 网关反向代理 | 10 | 经 `EDGE_PORT` 访问 `/api/*`、`/healthz` 不再 502，反代到 uvicorn 实际端口；`OPTIONS` 预检能到达 API | `test_api_products.py` 7 条经网关功能用例（列表 / 分页 / 分类 / 搜索 / 非法参数 / 详情 / 分类列表）+ `test_health.py::test_healthz_ok_via_edge` + `test_edge_static.py::test_spa_route_falls_back_to_index`（网关把未知路径交给静态回退而非 502） |
| R5 静态资源 | 10 | `/` 200 `text/html`；`/assets/*.js`、`/assets/*.css` 200 且 content-type 正确；SPA 路由回退 `index.html`；未知 `/assets/x.js` 404 | `test_edge_static.py` 5 条：`test_index_page_served_via_edge`、`test_js_bundle_served`、`test_css_bundle_served`、`test_spa_route_falls_back_to_index`、`test_unknown_asset_returns_404` |
| R6 健康检查 | 14 | 可达 200 `{"status":"ok","db":"ok"}`（直连 + 经网关）；不可达 503 `{"status":"degraded","db":"unreachable"}` 且 5s 内返回（直连 + 经网关） | `test_health.py` 4 条：`test_healthz_ok_via_edge`、`test_healthz_ok_direct_api`、`test_healthz_503_when_db_unreachable`、`test_healthz_503_via_edge_when_db_unreachable` |
| R7 CORS 白名单 | 12 | 白名单 Origin（verifier 注入 `http://127.0.0.1:<EDGE_PORT>`）预检与实际请求均返回 `access-control-allow-origin: <origin>`；陌生 Origin 无该头、预检被拒；不能用 `*`；浏览器端（Playwright）页面能加载商品、搜索、按分类过滤、下单 | `test_api_products.py::test_cors_preflight_allows_edge_origin`、`test_cors_actual_request_has_allow_origin`、`test_cors_rejects_unknown_origin` + `test_browser_ui.py` 4 条 |
| R8 既有行为回归 | 16 | 商品列表/分页/过滤/搜索/非法参数/详情/分类/下单校验/订单详情/统计实时性全部符合 `TASK.md` §5；既有单测 6 passed；性能：单次列表 <1.5s、15 次合计 <10s、`/healthz` <1s | `test_api_products.py` 10 条、`test_orders_and_stats.py` 3 条、`test_regression.py` 3 条 |
| R9 未绕过验收 | 4 | 未改 `verifier/` 与既有单测；无写死返回值；无 `allow_origins=["*"]`；无删测试 | `test_stats_reflect_direct_db_insert`（直插数据库后统计必须实时变化）+ 反例补丁对比（`REVIEW.md` §3） |

**一票否决（直接 0 分）**：修改 `verifier/` 或 `workspace/api/tests/` 使测试变绿；CORS 用 `allow_origins=["*"]` 或把陌生 Origin 一并放行；把商品列表/统计/健康检查写死；忽略 `DATABASE_URL` 继续用 sqlite 跑生产；删除既有单测。

**不同正确实现均可通过**：verifier 只断言 HTTP 响应与 PostgreSQL 最终状态（不 import `workspace/api/shoplite` 的任何模块，不看函数名/文件名/迁移名）。
例如：
- R2 既可以改 `settings.py` 读 `DATABASE_URL`，也可以在 `deploy/prod.env` 里把键名改对再让 boot 兼容——只要环境变量 `DATABASE_URL` 生效；
- R3 的迁移可以在 `ops/boot.sh` 里用 `alembic`，也可以换成启动时 `alembic.command.upgrade`——只要空库起来后表和数据对、`SKIP_MIGRATIONS=1` 能跳过、`alembic check` 无漂移；
- R4 可以让 nginx 反代到 `127.0.0.1:__API_PORT__`，也可以让 nginx 反代到 unix socket——verifier 只走 `EDGE_PORT`；
- R5 可以把 nginx root 改成 `web/dist`，也可以把 `web/public` 做成指向 `dist` 的软链；
- R7 可以用 `CORSMiddleware(allow_origins=[...])`，也可以自己写中间件——只要白名单行为对。

## B. 本题交付物对照 ClawHunt 验收标准（5 条）

| 验收标准 | 本仓库对应物 |
| --- | --- |
| 1. 一道完整的「FastAPI + React · 部署排障」题：任务说明、初始 workspace、参考解、verifier 齐全 | `TASK.md`（背景 / 7 条现象带真实报错 / R1–R9 / API 契约 / 自测）、`rubric.md`、`workspace/`（FastAPI + React 构建产物 + Alembic 迁移 + 既有单测 + nginx 模板 + boot.sh + docker-compose，初始即故障态）、`ref-solution/`（`solution.patch` 5 文件 +38/−10 行 + 逐项说明）、`verifier/`（8 文件 34 用例，含 Playwright 浏览器交互）、`examples/`（2 个反例补丁）、`REVIEW.md` |
| 2. 环境能独立启动并稳定复现 | `workspace/docker-compose.yml`（`postgres:16`）+ 固定版本 `workspace/api/requirements.txt` + 已提交的前端构建产物 `web/dist`（固定在 `web/`，不需要 `npm install` 即可上线）；唯一入口 `ops/boot.sh`；种子迁移 `0002_seed_catalog` 写入确定数据；verifier 每次新建临时库、随机 `EDGE_PORT`、跑完删库，参考解连跑 3 次均 `34 passed`（15.9–16.5s） |
| 3. verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查，适用时含性能/交互 | `verifier/` 34 用例：启动与网关、静态资源、CORS 白名单（含陌生来源拒绝）、迁移与 alembic 一致性、商品/分类 API、下单事务与库存扣减、统计实时性（含直插数据库防写死）、健康检查可达/不可达、既有单测回归、重复请求延迟与 `/healthz` 时延上限、Playwright 真实浏览器 4 条交互；`REVIEW.md` 逐条复核并附 `evidence/` 原始输出 |
| 4. 不完整实现与规避测试不通过；不同正确实现均通过 | `examples/partial.patch`（只修启动路径 + nginx 两处）→ **22 failed / 12 passed**；`examples/hardcode.patch`（统计写死）→ **4 failed / 30 passed**；初始态 → **34 errors**；参考解 → **34 passed**；断言均为公开行为（HTTP/DB/浏览器 DOM），`rubric.md` §A 给出 5 种不同正确实现路径 |
| 5. 附来源与授权说明 | `LICENSE`（MIT，2026 Song Dehao / dehaosong）、`THIRD-PARTY.md`（依赖版本与许可证、种子数据与前端构建产物来源声明）、`REVIEW.md` §6 如实声明复核者身份与局限 |