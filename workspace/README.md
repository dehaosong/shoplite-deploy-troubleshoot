# ShopLite v2.3（初始 workspace · 上线当天）

小型电商的商品目录与下单服务：

| 组件 | 技术 | 说明 |
| --- | --- | --- |
| API | FastAPI 0.116 + SQLAlchemy 2.1 + Alembic | `api/shoplite/`，uvicorn 启动 |
| Web | React 18 + Vite 5 | `web/`，构建产物 `web/dist/`（已随包提交，CI 由 `ops/build-web.sh` 生成） |
| 边缘网关 | nginx 1.18 | `deploy/nginx.conf.template`（`ops/boot.sh` 渲染后写到 `run/nginx.conf`） |
| 数据库 | PostgreSQL 16 | `docker-compose.yml` 的 `db` 服务（用户/密码/库名均为 `shoplite`） |

## 目录

```
api/                    FastAPI 应用
  shoplite/             settings / db / models / schemas / routers
  migrations/           Alembic 迁移（0001_init 建表，0002_seed_catalog 写种子数据）
  tests/                既有单测（sqlite + TestClient，不依赖 PostgreSQL）
web/                    React 前端（Vite；.env.production 里注入 API 基址）
deploy/prod.env         生产环境默认值（ops/boot.sh 加载，调用方传入的变量优先）
deploy/nginx.conf.template  nginx 配置模板（__ROOT__ / __RUN_DIR__ / __EDGE_PORT__ / __API_PORT__ 占位符）
ops/boot.sh             生产启动脚本（唯一入口）
ops/build-web.sh        重新构建前端（npm ci && npm run build）
run/                    运行时目录（pid / 日志 / 渲染后的 nginx.conf，已 gitignore）
```

## 本地起库

```bash
docker compose up -d db
# 或：已有 PostgreSQL 16，按 deploy/prod.env 默认值建库建用户（shoplite / shoplite / shoplite）
```

## 安装依赖

```bash
python3 -m pip install -r api/requirements.txt
```

## 生产启动（唯一入口）

```bash
bash ops/boot.sh          # 默认 API 127.0.0.1:8000，边缘网关 0.0.0.0:8080
```

`ops/boot.sh` 依次做三件事：加载 `deploy/prod.env` → 启动 uvicorn → 渲染并启动 nginx。
所有部署参数都来自环境变量（调用方传入优先）：`DATABASE_URL`、`API_PORT`、`EDGE_PORT`、`CORS_ORIGINS`。

## 接口一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/healthz` | 负载均衡探针（数据库可达时 200，不可达时 503） |
| GET | `/api/products` | 上架商品列表，支持 `category`、`q`、`limit`、`offset` |
| GET | `/api/products/{id}` | 商品详情 |
| GET | `/api/categories` | 分类列表（含每个分类的在售商品数） |
| POST | `/api/orders` | 下单（扣库存） |
| GET | `/api/orders/{id}` | 订单详情 |
| GET | `/api/stats/summary` | 商品/订单统计摘要 |
| GET | `/` | 前端页面（nginx 提供） |

## 既有单元测试

```bash
cd api && python3 -m pytest tests -q
```