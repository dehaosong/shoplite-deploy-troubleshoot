# THIRD-PARTY · 来源与授权说明

## 1. 本仓库内容来源

- `workspace/`（ShopLite 应用代码、React 前端源码与 `web/dist` 构建产物、`ops/boot.sh`、`deploy/nginx.conf.template`、`deploy/prod.env`、`docker-compose.yml`、Alembic 迁移与既有单测）、`verifier/`、`ref-solution/`、`examples/`、`TASK.md`、`rubric.md`、`REVIEW.md`、`evidence/` 均为**原创**，由作者（Song Dehao / dehaosong）为本题从零编写，以 MIT License 发布（见 `LICENSE`）。
- `web/dist/`（`index.html`、`assets/index-*.js`、`assets/index-*.css`）是用本仓库 `workspace/web/` 的源码、通过 `ops/build-web.sh`（`npm ci && vite build`）在作者本机构建出的产物，不含第三方模板或素材。
- 种子数据（6 个分类、18 个商品：SKU / 名称 / 描述 / 价格 / 库存 / 上下架状态）为**虚构样例数据**，不来自任何真实电商、真实订单或生产库；商品名称为通用品类描述，无品牌商标。
- 没有复制任何第三方代码片段、题目或数据集；没有真实凭证、个人信息或生产数据。
- `deploy/prod.env` 与 `docker-compose.yml` 里的数据库口令（`shoplite` / `shoplite`）为本地开发用占位值，不是任何真实环境的凭证；`web/.env.production` 里的 `http://127.0.0.1:8000/api` 为本机回环地址。

## 2. 运行依赖（由使用方通过 pip / npm / 系统包 / Docker 镜像安装，未随仓库分发）

| 组件 | 版本 | 许可证 | 用途 |
| --- | --- | --- | --- |
| FastAPI | 0.116.0 | MIT | Web 框架 |
| uvicorn | 0.40.0 | BSD-3-Clause | ASGI 服务器 |
| SQLAlchemy | 2.1.10 | MIT | ORM |
| Alembic | 1.20.1 | MIT | 数据库迁移 |
| psycopg（含 psycopg-binary） | 3.3.11 | LGPL-3.0-only | PostgreSQL 驱动 |
| pytest | 9.2.0 | MIT | 测试运行器（既有单测 + verifier） |
| httpx | 0.28.1 | BSD-3-Clause | 既有单测的 TestClient 传输层 |
| playwright（Python 包，verifier 可选依赖） | 1.66.1 | Apache-2.0 | 浏览器交互用例 `test_browser_ui.py` |
| React / ReactDOM | ^18.3.1 | MIT | 前端界面（`web/`，构建产物随仓库提交） |
| Vite / @vitejs/plugin-react | ^5.4.11 / ^4.3.4 | MIT | 前端构建工具（仅重新构建时需要） |
| nginx | 1.18.x（系统包） | BSD-2-Clause | 边缘网关（反向代理 + 静态资源） |
| PostgreSQL | 16.x（docker 镜像 `postgres:16`） | PostgreSQL License | 数据库 |
| Python | 3.12 | PSF License | 运行时 |
| Node.js | 22（仅重新构建前端时需要） | MIT | 构建运行时 |

## 3. 复核环境额外使用的工具（不随本仓库分发、不进入交付物）

| 组件 | 版本 | 说明 |
| --- | --- | --- |
| pgserver（pip 包，内置 PostgreSQL 16.2 二进制） | 0.1.4 | 复核机器没有 Docker，用它提供的 `initdb` / `pg_ctl` 在 `127.0.0.1:55432` 起了同版本（16.2）PostgreSQL 来跑 verifier，详见 `REVIEW.md` §1–§2 |
| Chromium（Playwright 预装构建 1169） | 1169 | 复核机预装于 `/opt/vm/preinstall/ms-playwright/`，供 `test_browser_ui.py` 的 4 条浏览器用例使用 |