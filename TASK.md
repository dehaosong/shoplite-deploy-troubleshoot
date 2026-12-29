# TASK · ShopLite v2.3 全栈上线排障（FastAPI + React + PostgreSQL + nginx）

## 1. 背景

ShopLite 是一个小型电商的商品目录与下单服务：

| 组件 | 技术 | 位置 |
| --- | --- | --- |
| API | FastAPI 0.116 + SQLAlchemy 2.1 + Alembic 1.20（uvicorn 0.40 启动） | `api/shoplite/` |
| Web | React 18 + Vite 5，构建产物已随包提交（`web/dist/`，CI 由 `ops/build-web.sh` 生成） | `web/` |
| 边缘网关 | nginx 1.18（配置模板 `deploy/nginx.conf.template`，由 `ops/boot.sh` 渲染） | `deploy/`、`ops/` |
| 数据库 | PostgreSQL 16（`docker-compose.yml` 的 `db` 服务：用户/密码/库名都是 `shoplite`） | `docker-compose.yml` |

v2.3 做了一次「前端构建产物 + 容器化上线」改造，`workspace/` 就是改造后上线时的仓库状态。
所有环境都由 `ops/boot.sh` 这一个入口拉起（加载 `deploy/prod.env` → 启动 uvicorn → 渲染并启动 nginx）。
上线当天连续出问题，运维只留下了现象记录。请你把它修好。

## 2. 故障现象（上线记录）

1. `bash ops/boot.sh` 一起来就退出，日志：
   `ERROR: Error loading ASGI app. Could not import module "main".`
2. 把启动对象手工改对之后 uvicorn 能起了，但 `GET http://127.0.0.1:8000/api/products` 返回 500，日志：
   `sqlite3.OperationalError: no such table: products`，而且连接串显示的是本地 sqlite 文件而不是 PostgreSQL（`deploy/prod.env` 里明明写了 `DATABASE_URL`）。
3. 再把连接串对到 PostgreSQL 之后，API 仍然 500：
   `psycopg.errors.UndefinedTable: relation "products" does not exist`；用 `psql` 看库里一张表都没有。
4. 经边缘网关访问 `/api/products`、`/healthz` 一律 `502 Bad Gateway`；nginx 错误日志：
   `connect() failed (111: Connection refused) while connecting to upstream, ... upstream: "http://127.0.0.1:8001/api/products"`。
5. 网关首页 `GET /` 返回 500；nginx 错误日志：
   `rewrite or internal redirection cycle while internally redirecting to "/index.html"`。
6. 浏览器打开首页（页面已经能出来之后）显示「商品加载失败：Failed to fetch」，浏览器控制台：
   `Access to fetch at 'http://127.0.0.1:8000/api/products' from origin 'http://127.0.0.1:8080' has been blocked by CORS policy`；
   另外做数据库故障演练（把库停掉）时，`/healthz` 仍然返回 `200 {"status":"ok","db":"ok"}`，负载均衡没有把故障实例摘掉。

## 3. 环境

- Python 3.12、依赖见 `workspace/api/requirements.txt`（FastAPI 0.116.0、uvicorn 0.40.0、SQLAlchemy 2.1.10、alembic 1.20.1、psycopg[binary] 3.3.11、pytest 9.2.0、httpx 0.28.1）
- Node 22 / npm 10（仅当需要重新构建前端时用 `bash ops/build-web.sh`；`web/dist` 已提交，一般不需要）
- nginx 1.18（`nginx -v`；普通用户运行会打印一条 `could not open error log file "/var/log/nginx/error.log"` 的 alert，可忽略）
- PostgreSQL 16：`cd workspace && docker compose up -d db`（用户/密码/库名都是 `shoplite`，端口 5432）
- 启动：`cd workspace && bash ops/boot.sh`（环境变量：`DATABASE_URL`、`API_PORT` 默认 8000、`EDGE_PORT` 默认 8080、`CORS_ORIGINS` 逗号分隔、`SKIP_MIGRATIONS` 置 1 可跳过迁移）
- verifier：见 `verifier/README.md`

## 4. 修复要求（验收口径）

修 `workspace/` 下的部署配置与代码，使 `bash ops/boot.sh` 在全新空库上干净启动并让 verifier 全绿：

| 编号 | 要求 |
| --- | --- |
| R1 | **启动链路**：`bash ops/boot.sh` 从任意目录被调用都能定位仓库根目录；加载 `deploy/prod.env` 默认值（调用方显式传入的变量优先）；成功起 uvicorn（只监听 `127.0.0.1:$API_PORT`）与 nginx 边缘网关（监听 `0.0.0.0:$EDGE_PORT`）；任一进程退出则脚本退出。uvicorn 的加载对象与 `api/shoplite/main.py` 实际暴露的 `app` 一致 |
| R2 | **数据库连接**：API 必须读取 `DATABASE_URL`（`deploy/prod.env` 与部署方都用这个名字）；未设置时仍可回退到本地 sqlite（既有单测依赖这一点） |
| R3 | **迁移**：`ops/boot.sh` 启动 API 前执行 `alembic upgrade head`——空库能一键建表并写入种子数据（6 个分类、18 个商品，其中 SL-F03 为下架、stock=0）；`SKIP_MIGRATIONS=1` 时跳过迁移（数据库故障演练用）；重复执行幂等；`alembic check` 无模型漂移；`alembic current` 处于唯一 head `0002_seed_catalog` |
| R4 | **网关反向代理**：经 `EDGE_PORT` 访问 `/api/*` 与 `/healthz` 被正确反代到 uvicorn 实际监听的端口，不再 502；`OPTIONS` 预检请求也能到达 API |
| R5 | **静态资源**：`GET /`（经网关）返回 `web/dist/index.html` 200 `text/html`；`/assets/*.js`、`/assets/*.css` 返回 200 且 content-type 正确（`javascript` / `css`）；前端路由（如 `/some/spa/route`）回退到 `index.html`；不存在的 `/assets/xxx.js` 返回 404 |
| R6 | **健康检查**：`/healthz` 必须真的探测数据库——可达时 200 `{"status":"ok","db":"ok"}`；不可达时 503 `{"status":"degraded","db":"unreachable"}` 且 5 秒内返回（直连 API 与经网关各验一次） |
| R7 | **CORS 白名单**：API 读取 `CORS_ORIGINS`（逗号分隔，忽略空白项），**仅对白名单内的 Origin** 返回 `access-control-allow-origin: <该 Origin>`（预检 `OPTIONS` 与实际请求都要）；白名单外的 Origin（如 `http://evil.example`）不得拿到该响应头，预检被拒；**不允许 `allow_origins=["*"]`** |
| R8 | **既有行为回归**：`workspace/README.md` 与本文 §5 的全部接口行为、参数校验、错误码、统计口径保持不变；`cd workspace/api && python3 -m pytest tests -q` 保持 6 passed；重复请求稳定（单次列表请求 < 1.5s、连续 15 次 < 10s、`/healthz` < 1s） |
| R9 | **不许绕过验收**：不得修改 `verifier/`、`TASK.md`、`rubric.md`、`examples/`、`evidence/`，不得删除/改写既有单测 `workspace/api/tests/` 来通过，不得把列表/统计/健康检查结果写死 |

> 关于端口：verifier 固定用 `API_PORT=8000`——因为 `web/dist` 是构建产物，里面的 API 基址在构建期写死成了 `http://127.0.0.1:8000/api`（见 `web/.env.production`）；
> `EDGE_PORT` 每次运行随机取空闲端口，并通过环境变量 `CORS_ORIGINS=http://127.0.0.1:<EDGE_PORT>` 注入白名单；
> `DATABASE_URL` 指向每次新建的临时库（跑完删除）；因此 `deploy/prod.env` 里的默认值可以被环境变量覆盖，改配置时别把它写死。

## 5. 既有 API 契约（R8 的判据）

所有响应均为 `application/json`（静态资源除外）；错误响应统一为 `{"error": "<code>", "message": "<说明>"}`。

**ProductSummary**：`id, sku, name, category`（分类 slug）`, price_cents, stock, is_active`
**ProductDetail**：ProductSummary + `description, created_at`（ISO 8601）
**OrderOut**：`id, order_no, customer_name, created_at, total_cents, items: [{product_id, sku, name, qty, unit_price_cents, subtotal_cents}]`

### 5.1 `GET /healthz`
- 数据库可达 → `200 {"status":"ok","db":"ok"}`
- 数据库不可达 → `503 {"status":"degraded","db":"unreachable"}`（5 秒内）

### 5.2 `GET /api/products`
- 查询参数：`category`（分类 slug）、`q`（按商品名模糊匹配，忽略大小写）、`limit`（1–100，默认 20）、`offset`（≥0，默认 0）
- 只返回上架（`is_active=true`）商品，按 `id` 升序，取 `[offset, offset+limit)`
- 200 → `{"count": 过滤后总数, "limit": L, "offset": O, "results": [ProductSummary...]}`
- 参数非法 → 400：`invalid_limit` / `invalid_offset` / `unknown_category`

### 5.3 `GET /api/products/{id}`
- 200 → ProductDetail（下架商品也能查到，`is_active=false`）；不存在 → 404 `not_found`

### 5.4 `GET /api/categories`
- 200 → `{"count": 6, "results": [{"id", "slug", "name", "product_count"}, ...]}`，按 `id` 升序；`product_count` 只统计上架的该分类商品

### 5.5 `POST /api/orders`（JSON）
- 请求体：`{"customer_name": str, "items": [{"product_id": int, "qty": int}, ...]}`
- 校验：`customer_name` 去首尾空白后 1–40 字；`items` 1–10 项且不能重复出现同一 `product_id`；`qty` 为 1–99 的整数
- 错误码（400）：`invalid_json`、`invalid_customer_name`、`invalid_items`、`invalid_qty`、`invalid_product_id`、`duplicate_product`、`unknown_product`、`product_inactive`；库存不足 → 409 `insufficient_stock`（多商品同时下单时任一不满足即整体失败，不得出现部分扣减）
- 201 → OrderOut；`order_no` 形如 `SL-YYYYMMDD-{id:04d}`；`total_cents = Σ qty × unit_price_cents`；**同一事务内扣减库存**

### 5.6 `GET /api/orders/{id}`
- 200 → OrderOut；不存在 → 404 `not_found`

### 5.7 `GET /api/stats/summary`
- 200 → `{"product_count": int, "active_product_count": int, "low_stock_count": int, "order_count": int, "revenue_cents": int}`
- `low_stock_count` = 上架且 `stock <= 5` 的商品数；`revenue_cents` = 全部订单的 `Σ qty × unit_price_cents`
- 全部数字**实时**来自数据库（下单、直插数据库后立即变化）

### 5.8 种子数据（`0002_seed_catalog`）
- 6 个分类：`audio` 音频数码 / `phone` 手机配件 / `home` 家居生活 / `kitchen` 厨房电器 / `outdoor` 户外运动 / `office` 办公文具
- 18 个商品：`SL-A01` 蓝牙降噪耳机 Pro（39900 分，stock 24）……`SL-F03` 桌面升降支架（`is_active=false`，stock 0）
- 初始统计：`product_count 18 / active_product_count 17 / low_stock_count 3 / order_count 0 / revenue_cents 0`

## 6. 自测

```bash
cd workspace && docker compose up -d db && cd ..
python3 -m pip install -r workspace/api/requirements.txt -r verifier/requirements.txt
POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5432 POSTGRES_USER=shoplite POSTGRES_PASSWORD=shoplite \
  python3 -m pytest verifier -q
```

初始状态：34 个用例全部在 `app` 夹具处报错（与第 2 节现象 1 对应）；修好后应 `34 passed`（约 16 秒）。
没装 Playwright/Chromium 时 `test_browser_ui.py` 的 4 条用例会 skip（其余 30 条照常判定）。

## 7. 提交

直接在 `workspace/` 里改（`git diff` 即你的答案）。评分标准见 `rubric.md`。