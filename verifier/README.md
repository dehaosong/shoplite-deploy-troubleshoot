# verifier 使用说明

verifier 只通过**公开行为**验收：把 `workspace/` 拷到临时目录 → 用 `bash ops/boot.sh` 起服务（uvicorn + nginx）→ 发 HTTP 请求（主要经边缘网关 `EDGE_PORT`，少量直连 API）→ 直接查 PostgreSQL 落库结果 → 用真实浏览器（Playwright/Chromium）走一遍页面。
它不 `import` `workspace/api/shoplite` 的任何模块，也不看实现细节（改什么文件、怎么改都行，只要行为对）。

## 依赖

- Python 3.12，且已装好 `workspace/api/requirements.txt`（FastAPI、uvicorn、SQLAlchemy、alembic、psycopg）
- `pip install -r verifier/requirements.txt`（pytest 9.2.0、psycopg[binary]；可选 playwright 1.66.1）
- `nginx` 在 `PATH` 里（`nginx -v` 能跑；复核机为 1.18.0）
- 一个可连接的 PostgreSQL 16，且该用户有 `CREATEDB` 权限。默认值对应 `workspace/docker-compose.yml` 的 `db` 服务：
  `POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5432 POSTGRES_USER=shoplite POSTGRES_PASSWORD=shoplite`
- 端口：**`API_PORT=8000` 必须空闲**（`web/dist` 里的 API 基址是构建期写死的 `http://127.0.0.1:8000/api`；被占用时 verifier 以 `pytest.exit(3)` 退出并提示）；`EDGE_PORT` 每次随机取空闲端口，通过 `CORS_ORIGINS=http://127.0.0.1:<EDGE_PORT>` 注入给 API。

## 运行

```bash
cd workspace && docker compose up -d db && cd ..
python3 -m pip install -r workspace/api/requirements.txt -r verifier/requirements.txt
POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5432 POSTGRES_USER=shoplite POSTGRES_PASSWORD=shoplite \
  python3 -m pytest verifier -q
```

在仓库根目录下运行即可（`pytest.ini` 已把 `testpaths` 指到 `verifier`）。
verifier 每次会新建一个临时数据库（`shoplite_v_<随机>`），以生产方式（`bash ops/boot.sh`）起服务：`DATABASE_URL` 指向该临时库、`API_PORT=8000`、随机 `EDGE_PORT`、`CORS_ORIGINS=http://127.0.0.1:<EDGE_PORT>`、`SKIP_MIGRATIONS=0`；跑完杀进程组并 `DROP DATABASE ... WITH (FORCE)`，不会碰 `shoplite` 库本身。

## 覆盖内容（34 个用例）

| 文件 | 条数 | 覆盖 |
| --- | --- | --- |
| `test_api_products.py` | 10 | 经网关的商品列表（上架 17 条）、分页（limit/offset）、分类过滤、名称搜索 `q`、非法参数 400（`invalid_limit`/`invalid_offset`/`unknown_category`）、商品详情（含下架商品）、分类列表（含 `product_count`）；CORS 预检允许 → 200 + `access-control-allow-origin`、实际请求带该头、陌生 Origin（`http://evil.example`）预检被拒且不得带 allow-origin |
| `test_browser_ui.py` | 4 | Playwright 真实浏览器：首页渲染 17 张商品卡片（含 SKU 与库存文本）、搜索「蓝牙」→ 2 张、点分类 chip 过滤、填姓名 + 数量下单成功（显示订单号与金额，统计随下单变化） |
| `test_edge_static.py` | 5 | 经网关：`/` 200 `text/html`、`/assets/*.js` 200 且是 javascript content-type、`/assets/*.css` 200 且是 css、未知前端路由回退 `index.html`、不存在的 `/assets/nope.js` 404 |
| `test_health.py` | 4 | `/healthz` 可达 200 `{"status":"ok","db":"ok"}`（直连 + 经网关）；`degraded` 实例（`SKIP_MIGRATIONS=1`、`DATABASE_URL` 端口 1）返回 503 `{"status":"degraded","db":"unreachable"}` 且 5 秒内（直连 + 经网关） |
| `test_migrations.py` | 5 | PostgreSQL 里 5 张表存在（categories/products/orders/order_items/alembic_version）；`alembic current` 在唯一 head `0002_seed_catalog`；重复 `upgrade head` 幂等（products 仍 18 行）；`alembic check` 无漂移；种子数据 6 分类 / 18 商品、`SL-A01` 39900、`SL-F03` `is_active=false` |
| `test_orders_and_stats.py` | 3 | 经网关下单：`order_no` 形如 `SL-YYYYMMDD-0001`、`total_cents` 计算、库存扣减、统计 `order_count`/`revenue_cents` 变化、订单落库 + `GET /api/orders/{id}`；9 种校验错误（`insufficient_stock` 409、`unknown_product`、`product_inactive`、`invalid_qty`、`invalid_items`、`invalid_customer_name`、`duplicate_product`、`invalid_json`、订单 404）；**直插数据库**一个商品后列表/搜索/统计必须实时变化（防写死），删掉后统计复原 |
| `test_regression.py` | 3 | 既有单测 `pytest tests -q`（6 条，sqlite）通过；连续 15 次 `GET /api/products` 均 200 且最慢 < 1.5s、合计 < 10s；`/healthz` < 1s |

> 用例顺序有依赖：`test_browser_ui.py` 里会下一单（SL-A01 × 2 → 库存 24→22、order_count 1、revenue 79800），后面的 `test_orders_and_stats.py` 用**相对变化量**断言，`test_regression.py` 不受影响。

## 浏览器用例说明

- `browser` 夹具先尝试 `CHROMIUM_EXECUTABLE` 指定的路径；否则按 `PLAYWRIGHT_BROWSERS_PATH` → `~/.cache/ms-playwright` → `/opt/vm/preinstall/ms-playwright` 搜索 `chromium-*/chrome-linux/chrome`（或 `chromium_headless_shell-*/chrome-linux/headless_shell`）。
  复核机用的是预装的 `chromium-1169`：`/opt/vm/preinstall/ms-playwright/chromium-1169/chrome-linux/chrome`。
- 没装 `playwright` 或找不到可用 Chromium 时，`test_browser_ui.py` 的 4 条会 `skip`（并在原因里说明），其余 30 条照常判定。**判分时请把 skip 当作未验证**；建议在带 Chromium 的环境执行，或用 `CHROMIUM_EXECUTABLE=/path/to/chrome` 指定。

## 单独看初始状态的失败（预期）

```bash
python3 -m pytest verifier -q      # 初始 workspace：34 errors（首个错误：uvicorn 报 Could not import module "main"）
bash ref-solution/apply.sh && python3 -m pytest verifier -q   # 参考解：34 passed（约 16 秒）
git checkout -- workspace          # 还原初始态
```

## 已知环境注意点

- `nginx` 以普通用户运行会打印 `could not open error log file: "/var/log/nginx/error.log" (13: Permission denied)` 的 alert，不影响启动与请求（nginx 之后用配置里 `__RUN_DIR__/logs/error.log`）。
- `deploy/prod.env` 默认 `EDGE_PORT=8080`；verifier 不用它（每次随机 `EDGE_PORT`），但如果你机器 8080 被占用，手工 `bash ops/boot.sh` 冒烟时请显式传 `EDGE_PORT=8180` 之类。
- 需要 `python3` 命令能在 `PATH` 里直接调用（`ops/boot.sh` 与 verifier 的 `alembic` / 既有单测子进程都调用 `python3`）。