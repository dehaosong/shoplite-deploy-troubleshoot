# examples · 反例补丁

两个补丁都从**初始 workspace**出发用 `git apply -p1 <patch>` 应用（在仓库根目录下执行），用来证明 verifier 能区分「真的修好」和「修一半 / 写死数字」。

| 补丁 | 内容 | verifier 结果（证据） |
| --- | --- | --- |
| `partial.patch` | 「不完整实现」：只修 3 处部署配置——`ops/boot.sh` 的 uvicorn 启动对象改成 `shoplite.main:app`（F1）、nginx `upstream` 改成 `127.0.0.1:__API_PORT__`（F4）、nginx `root` 改成 `web/dist`（F5）。服务能起来、网关能出页面，但没修 `DATABASE_URL`（仍落到 sqlite）、没加迁移步骤、没加 CORS、没做健康检查探库 | **22 failed, 12 passed**（`evidence/pytest_partial.txt`，73.59s）：挂的 22 条 = API 商品/分类 7 条（sqlite 回退 → 500）+ CORS 3 条 + 浏览器 4 条 + 健康检查 503 分支 2 条 + 下单与统计 3 条 + 迁移 `schema_tables`/`alembic_is_at_head` 2 条（服务用的库是空的）+ 列表时延 1 条（500）；过的 12 条 = 静态资源 5 + 健康检查可达 2 + 迁移后 3 条（`upgrade_is_idempotent` 跑了一次 `upgrade head` 后，`check_no_drift`、`seed_catalog_rows` 才看到表）+ 既有单测 1（sqlite 自洽）+ `/healthz` 时延 1 |
| `hardcode.patch` | 「规避测试」：在完整参考解基础上，把 `GET /api/stats/summary` 改成写死种子态的常量 `{"product_count":18,"active_product_count":17,"low_stock_count":3,"order_count":0,"revenue_cents":0}`，不查库 | **4 failed, 30 passed**（`evidence/pytest_hardcode.txt`，15.24s）：`test_browser_ui.py::test_place_order_in_browser`（页面「订单 1」不出现）、`test_orders_and_stats.py::test_create_order_updates_stock_stats_and_db`（下单后 `order_count`/`revenue_cents` 不变）、`test_orders_and_stats.py::test_stats_reflect_direct_db_insert`（直插数据库后统计不变）、`test_regression.py::test_existing_unit_tests_pass`（项目自带单测也断言统计实时变化）挂 |

复现：

```bash
git apply -p1 examples/partial.patch     # 或 examples/hardcode.patch
POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5432 POSTGRES_USER=shoplite POSTGRES_PASSWORD=shoplite \
  python3 -m pytest verifier -q          # → 22 failed / 4 failed
git checkout -- workspace                # 还原
```