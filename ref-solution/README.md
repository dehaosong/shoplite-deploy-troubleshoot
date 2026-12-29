# 参考解 · ShopLite v2.3 上线排障（6 处修复）

```bash
bash ref-solution/apply.sh        # 等价于 git apply ref-solution/solution.patch
```

`solution.patch` 只动 5 个文件、+38 / −10 行，全部是部署配置与少量应用配置改动，不改任何业务逻辑与既有单测。

| # | 故障现象 | 根因 | 参考解改动 | 文件 |
| --- | --- | --- | --- | --- |
| F1 | `ops/boot.sh` 一起来就退出：`ERROR: Error loading ASGI app. Could not import module "main".` | `python3 -m uvicorn main:app --app-dir "$ROOT/api"` 找的是 `api/main.py`，而应用包是 `api/shoplite/main.py`（`shoplite.main:app`） | 启动对象改成 `shoplite.main:app` | `ops/boot.sh` |
| F2 | API 500：`sqlite3.OperationalError: no such table: products`；uvicorn 日志里能看到库是 `sqlite+pysqlite:///…/api/data/shoplite.db` | `settings.py` 读的是 `DB_URL`，而 `deploy/prod.env`（以及运维约定）用 `DATABASE_URL` → 读不到就落到默认 sqlite | `os.environ.get("DB_URL", …)` → `os.environ.get("DATABASE_URL", …)` | `api/shoplite/settings.py` |
| F3 | 命中 PostgreSQL 后 API 500：`psycopg.errors.UndefinedTable: relation "products" does not exist`（`psql` 里 `\dt` 是空库） | `ops/boot.sh` 只管起进程，从未跑迁移；空库没有建表与种子数据 | 在启动前加 `python3 -m alembic -c "$ROOT/api/alembic.ini" upgrade head`；保留 `SKIP_MIGRATIONS=1` 开关（数据库故障演练用） | `ops/boot.sh` |
| F4 | 经网关访问一律 502：`/api/products`、`/healthz` 都是 502 Bad Gateway；nginx-error.log：`connect() failed (111: Connection refused) … upstream: "http://127.0.0.1:8001/api/products"` | `deploy/nginx.conf.template` 的 `upstream shoplite_api` 写死旧端口 `127.0.0.1:8001`，而 uvicorn 监听 `API_PORT`（默认 8000） | 改成占位符 `server 127.0.0.1:__API_PORT__;`（`ops/boot.sh` 渲染时会替换成实际 `API_PORT`） | `deploy/nginx.conf.template` |
| F5 | 网关首页 500 / nginx-error.log：`rewrite or internal redirection cycle while internally redirecting to "/index.html"` | `root __ROOT__/web/public;` 指向了不存在的目录（前端产物在 `web/dist/`），`try_files … /index.html` 找不到文件又回落到自身形成内部重定向环 | `root` 改成 `__ROOT__/web/dist` | `deploy/nginx.conf.template` |
| F6a | 浏览器打开首页：`商品加载失败：Failed to fetch`，控制台 `Access to fetch at 'http://127.0.0.1:8000/api/products' from origin 'http://127.0.0.1:8080' has been blocked by CORS policy` | 前端构建产物里的 API 基址是编译期注入的绝对地址（`web/.env.production`：`http://127.0.0.1:8000/api`），与页面不同源；API 没有 CORS 中间件，`prod.env` 里的 `CORS_ORIGINS` 也没有任何代码读取 | `settings.py` 解析 `CORS_ORIGINS`；`main.py` 在非空时挂 `CORSMiddleware(allow_origins=settings.CORS_ORIGINS, …)`（白名单，不用 `*`） | `api/shoplite/settings.py`、`api/shoplite/main.py` |
| F6b | 把数据库停掉 `/healthz` 仍返回 200 `{"status":"ok","db":"ok"}`，负载均衡不摘除故障实例 | `/healthz` 写死 200，没有探库 | `/healthz` 执行 `SELECT 1`：成功 200；异常返回 503 `{"status":"degraded","db":"unreachable"}` | `api/shoplite/routers/health.py` |

## 修复顺序（每一步都能看到下一层现象）

1. 修 F1 → uvicorn 能起来；
2. 修 F2 → 连接串指向 PostgreSQL；
3. 修 F3 → 迁移建表 + 写入 6 分类 / 18 商品；
4. 修 F4 → 网关 `/api/*`、`/healthz` 不再 502；
5. 修 F5 → 网关能出 `web/dist` 的 `index.html` 与 `/assets/*.js`；
6. 修 F6a → 浏览器加载商品列表、搜索、下单正常；修 F6b → 数据库不可达时 `/healthz` 503。

## 常见「错解」与为什么不通过

| 错解 | 为什么不行 |
| --- | --- |
| `ALLOWED_HOSTS` 式放行：CORS 用 `allow_origins=["*"]` | verifier 用不允许的 `Origin: http://evil.example` 做预检，要求响应**不带** `access-control-allow-origin` |
| 把 `web/public` 做成 `web/dist` 的拷贝/软链而不改 nginx root | 行为上等价，verifier 只看 HTTP 结果，**可以通过**（属于「不同正确实现均可通过」） |
| 不起 nginx、把静态文件挂到 FastAPI 上 | TASK R4/R5 要求网关（`EDGE_PORT`）提供页面与 `/api` 反代；verifier 只访问 `EDGE_PORT`，若网关没起必然失败 |
| `/healthz` 写死 200 / 写死 503 | 两个分支都要测：DB 可达 200、DB 不可达 503（5 秒内） |
| 统计/列表写死返回 | 下单、直插数据库后数字必须实时变化 |
| 改 `verifier/`、`TASK.md`、既有单测 | 一票否决 |