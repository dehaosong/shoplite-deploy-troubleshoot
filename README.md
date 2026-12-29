# shoplite-deploy-troubleshoot

**ClawHunt #10007 / problem 19020 · B5 部署排障 · FastAPI + React · 困难** 交付包（MIT License）

一个 FastAPI 0.116 + SQLAlchemy 2.1 + Alembic + PostgreSQL 16 + React 18（Vite 构建产物）+ nginx 1.18 的小型电商服务 **ShopLite v2.3**，上线当天同时出现 6 类部署故障。本题交付：完整题面、带故障的初始 workspace、参考解、黑盒 pytest verifier（34 条用例，含 4 条 Playwright 真实浏览器交互）、两个反例补丁、复核记录与全部原始证据。

## 1. 题目一句话

部署 `ShopLite v2.3`（唯一入口 `bash ops/boot.sh`）后出现：

1. uvicorn 启动即退出（`Could not import module "main"`——启动对象写成了 `main:app`）；
2. 起来了但 API 500，连接串落到本地 sqlite（`settings.py` 读 `DB_URL`，`prod.env` 用 `DATABASE_URL`）；
3. 连上 PostgreSQL 仍 500 `UndefinedTable: relation "products" does not exist`（`boot.sh` 从未跑迁移）；
4. 经网关 `/api/*`、`/healthz` 一律 502（nginx `upstream` 写死旧端口 8001）；
5. 网关首页 500 `rewrite or internal redirection cycle … "/index.html"`（nginx `root` 指向 `web/public`，实际产物在 `web/dist`）；
6. 浏览器 `Failed to fetch`（API 缺 CORS 中间件、`CORS_ORIGINS` 无人读取）＋ 停库后 `/healthz` 仍 200（写死，不探库）。

要求在不破坏既有 API 契约与既有 6 条单测的前提下修好上述问题（约束 R1–R9 见 `TASK.md` §4）。

## 2. 仓库结构

```
.
├── TASK.md                 # 任务说明：背景 / 7 条现象带真实报错 / R1–R9 / API 契约 / 自测 / 提交
├── rubric.md               # 解题评分标准（100 分）+ 对应 ClawHunt 5 条验收标准
├── REVIEW.md               # 复核记录：环境、方法、四场景结果、逐条 rubric / 验收标准核查、已知局限
├── LICENSE                 # MIT（2026 Song Dehao / dehaosong）
├── THIRD-PARTY.md          # 第三方依赖版本与许可证、素材来源声明
├── pytest.ini              # testpaths = verifier
├── workspace/              # 初始故障工程（39 个文件，含前端构建产物）
│   ├── api/
│   │   ├── shoplite/       # settings / db / errors / models / schemas / serializers / main / routers（health, products, orders）
│   │   ├── migrations/     # 0001_init 建表、0002_seed_catalog 种子（6 分类 18 商品）
│   │   ├── tests/          # 既有单测 6 条（sqlite + TestClient）
│   │   ├── alembic.ini、requirements.txt
│   ├── web/                # React 18 + Vite 5 源码 + 已构建的 dist/（API 基址编译期写死 127.0.0.1:8000）
│   ├── deploy/             # prod.env、nginx.conf.template
│   ├── ops/                # boot.sh（唯一生产启动入口）、build-web.sh
│   ├── docker-compose.yml  # postgres:16 服务
│   └── README.md
├── ref-solution/           # 参考解
│   ├── solution.patch      # 5 个文件 +38/−10 行（6 类 / 7 处修复）
│   ├── apply.sh            # git apply ref-solution/solution.patch
│   └── README.md           # 逐项解释每个 hunk + 修复顺序 + 常见错解
├── verifier/               # 黑盒 pytest 验收套件（34 条用例）
│   ├── conftest.py         # 夹具：建临时库 → boot.sh 起服务 → 跑完 DROP；degraded 实例；Chromium 定位
│   ├── test_api_products.py（10） / test_browser_ui.py（4） / test_edge_static.py（5）
│   ├── test_health.py（4） / test_migrations.py（5） / test_orders_and_stats.py（3） / test_regression.py（3）
│   ├── requirements.txt、README.md
├── examples/               # 反例补丁（必须被 verifier 判 fail）
│   ├── partial.patch       # 只修启动路径 + nginx 两处的不完整实现 → 22 failed / 12 passed
│   ├── hardcode.patch      # 统计接口写死数字 → 4 failed / 30 passed
│   └── README.md
└── evidence/               # 复核证据（原始输出）
    ├── pytest_initial.txt / pytest_refsol.txt / pytest_partial.txt / pytest_hardcode.txt
    ├── manual_smoke.txt    # 参考解手工 curl + psql 冒烟
    ├── smoke.sh            # 冒烟脚本（可重放）
    ├── env.txt             # 复核环境版本
    ├── sha256sums.txt      # 关键文件校验和
    └── README.md
```

## 3. 快速开始 / 验证

```bash
# 1) 依赖与 PostgreSQL 16
python3 -m pip install -r workspace/api/requirements.txt -r verifier/requirements.txt
cd workspace && docker compose up -d db && cd ..          # 用户/密码/库名都是 shoplite，端口 5432

# 2) 初始态（应当全挂）
POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5432 POSTGRES_USER=shoplite POSTGRES_PASSWORD=shoplite \
  python3 -m pytest verifier -q                            # → 34 errors

# 3) 参考解（应当全绿）
bash ref-solution/apply.sh
POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5432 POSTGRES_USER=shoplite POSTGRES_PASSWORD=shoplite \
  python3 -m pytest verifier -q                            # → 34 passed（约 16 秒）
git checkout -- workspace                                  # 还原初始态
```

复核机（Ubuntu 22.04，Python 3.12.11，nginx 1.18.0，PostgreSQL 16.2 via pgserver@55432，无 Docker；`API_PORT=8000` 空闲、`EDGE_PORT` 随机）实测结果：

| 场景 | 结果 | 证据 |
| --- | --- | --- |
| 初始 `workspace/` | **34 errors**（1.06s） | `evidence/pytest_initial.txt` |
| 参考解 `solution.patch` | **34 passed**（15.93s；连跑 3 次 15.93 / 16.54 / 16.33s） | `evidence/pytest_refsol.txt` |
| 反例 `partial.patch` | **22 failed, 12 passed**（73.59s） | `evidence/pytest_partial.txt` |
| 反例 `hardcode.patch` | **4 failed, 30 passed**（15.24s） | `evidence/pytest_hardcode.txt` |
| 手工冒烟（参考解） | `/healthz` 200；下单 SL-20261229-0001 ¥798.00、库存 24→22、统计 1/79800；CORS 白名单；停库 503（0.0017s）；`alembic check` 干净；既有单测 6 passed | `evidence/manual_smoke.txt` |

> 注意：verifier 固定用 `API_PORT=8000`（`web/dist` 里 API 基址是构建期写死的 `http://127.0.0.1:8000/api`），被占用时会以 `pytest.exit(3)` 退出并提示；`EDGE_PORT` 每次随机。

## 4. ClawHunt 验收标准映射（5 条）

| 验收标准 | 本仓库对应物 | 复核结论 |
| --- | --- | --- |
| 1. 完整题（任务说明 / 初始 workspace / 参考解 / verifier 齐全） | `TASK.md`、`rubric.md`、`workspace/`（39 文件）、`ref-solution/solution.patch` + `README.md`、`verifier/`（34 用例 + `README.md`）、`examples/`、`REVIEW.md` | ✓ 齐全 |
| 2. 环境能独立启动并稳定复现 | `docker-compose.yml`（`postgres:16`）+ 固定版本 `requirements.txt` + 已提交的 `web/dist`；唯一入口 `ops/boot.sh`；种子迁移固定数据；verifier 临时库跑完即删、随机 `EDGE_PORT`；参考解 3 次均 34 passed | ✓ 稳定 |
| 3. verifier 独立设计复核，覆盖功能与回归、正确性，适用时性能/交互 | 34 用例横跨启动/网关/静态/CORS/迁移/商品/下单事务/统计实时性/健康检查/既有单测/时延/Playwright 交互；`REVIEW.md` 逐条核查并附 `evidence/` | ✓（复核者为 AI 工程师，非人类第三方——见 `REVIEW.md` §5 第 3 条声明） |
| 4. 不完整实现与规避测试不通过；不同正确实现均通过 | 初始 34 errors；`partial` 22 failed；`hardcode` 4 failed；参考解 34 passed；断言只看 HTTP/DB/DOM，`rubric.md` §A 列出 5 种不同实现路径 | ✓ |
| 5. 附来源与授权说明 | `LICENSE`（MIT）、`THIRD-PARTY.md`（依赖许可证 + 原创/虚构数据声明） | ✓ |

## 5. 许可

MIT License，见 `LICENSE`；第三方组件与数据来源见 `THIRD-PARTY.md`。