#!/usr/bin/env bash
# ShopLite v2.3 参考解 · 手工冒烟（curl + psql）
# 用法：bash smoke.sh <repo 路径>  ——需本机已有可连的 PostgreSQL（默认 127.0.0.1:55432，用户/密码 shoplite）
set -u
REPO="${1:?repo path}"
PGBIN=/home/user/.local/lib/python3.12/site-packages/pgserver/pginstall/bin
PGHOST_=127.0.0.1; PGPORT_=55432; PGUSER_=shoplite
PSQL="$PGBIN/psql -h $PGHOST_ -p $PGPORT_ -U $PGUSER_"

WORK=$(mktemp -d)
cp -a "$REPO/workspace" "$WORK/workspace"
cd "$WORK/workspace" || exit 1
unset PYTHONPATH

echo "### 0. 准备干净数据库 + 应用参考解补丁"
(cd "$REPO" && git diff --stat | tail -1)
$PSQL -d postgres -qAtc "DROP DATABASE IF EXISTS shoplite_smoke WITH (FORCE)" -c "CREATE DATABASE shoplite_smoke"

export DATABASE_URL="postgresql+psycopg://shoplite:shoplite@127.0.0.1:55432/shoplite_smoke"
export API_PORT=8000 EDGE_PORT=8180 CORS_ORIGINS="http://127.0.0.1:8180" SKIP_MIGRATIONS=0

setsid bash ops/boot.sh > "$WORK/boot.log" 2>&1 &
BOOT=$!
for i in $(seq 1 80); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8180/healthz 2>/dev/null || true)
  [ "$code" = "200" ] && break
  sleep 0.25
done
echo "boot.sh pid=$BOOT  等待就绪用了约 $((i/4))s   healthz http=$code"

echo; echo "### 1. 启动日志（boot.log 摘要）"
grep -E "^\[boot\]|Application startup complete|nginx: " "$WORK/boot.log" | head -12

echo; echo "### 2. /healthz"
echo "GET http://127.0.0.1:8180/healthz -> $(curl -s -w ' [http %{http_code}]' http://127.0.0.1:8180/healthz)"
echo "GET http://127.0.0.1:8000/healthz -> $(curl -s -w ' [http %{http_code}]' http://127.0.0.1:8000/healthz)"

echo; echo "### 3. 首页与静态资源（nginx 直出）"
echo "GET / -> http $(curl -s -o /tmp/smoke_index.html -w '%{http_code} %{content_type}' http://127.0.0.1:8180/)  bytes=$(wc -c < /tmp/smoke_index.html)"
JS=$(ls web/dist/assets/*.js | head -1 | xargs basename)
CSS=$(ls web/dist/assets/*.css | head -1 | xargs basename)
echo "GET /assets/$JS -> http $(curl -s -o /dev/null -w '%{http_code} %{content_type}' http://127.0.0.1:8180/assets/$JS)"
echo "GET /assets/$CSS -> http $(curl -s -o /dev/null -w '%{http_code} %{content_type}' http://127.0.0.1:8180/assets/$CSS)"
echo "GET /some/spa/route -> http $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8180/some/spa/route)（SPA 回退 index.html）"

echo; echo "### 4. 商品目录（经网关）"
echo "GET /api/products?limit=3 -> $(curl -s 'http://127.0.0.1:8180/api/products?limit=3' | jq -c '{count, n:(.results|length), first:.results[0].sku}')"
echo "GET /api/products?q=蓝牙 -> $(curl -s --get --data-urlencode 'q=蓝牙' 'http://127.0.0.1:8180/api/products' | jq -c '{count, skus:[.results[].sku]}')"
echo "GET /api/products?category=kitchen&limit=2 -> $(curl -s 'http://127.0.0.1:8180/api/products?category=kitchen&limit=2' | jq -c '{count, skus:[.results[].sku]}')"
echo "GET /api/categories -> $(curl -s http://127.0.0.1:8180/api/categories | jq -c '{count, rows:[.results[]|"\(.slug):\(.product_count)"]}')"
echo "GET /api/products/2 -> $(curl -s http://127.0.0.1:8180/api/products/2 | jq -c '{id,sku,name,price_cents}')"
echo "GET /api/products?limit=0 -> $(curl -s -w ' [http %{http_code}]' 'http://127.0.0.1:8180/api/products?limit=0')"

echo; echo "### 5. 下单（经网关）→ 库存/统计/落库"
echo "GET /api/products/1 下单前 stock=$(curl -s http://127.0.0.1:8180/api/products/1 | jq .stock)"
ORDER=$(curl -s -X POST http://127.0.0.1:8180/api/orders -H 'Content-Type: application/json' \
  -d '{"customer_name":"冒烟买家","items":[{"product_id":1,"qty":2}]}')
echo "POST /api/orders -> $(echo "$ORDER" | jq -c '{id,order_no,customer_name,total_cents,items:[.items[]|{sku,qty,subtotal_cents}]}')"
echo "GET /api/products/1 下单后 stock=$(curl -s http://127.0.0.1:8180/api/products/1 | jq .stock)"
echo "GET /api/stats/summary -> $(curl -s http://127.0.0.1:8180/api/stats/summary | jq -c .)"
OID=$(echo "$ORDER" | jq .id)
echo "GET /api/orders/$OID -> $(curl -s http://127.0.0.1:8180/api/orders/$OID | jq -c '{order_no,total_cents}')"
echo "psql: orders=$( $PSQL -d shoplite_smoke -qAtc 'SELECT count(*) FROM orders' ) order_items=$( $PSQL -d shoplite_smoke -qAtc 'SELECT count(*) FROM order_items' ) product1_stock=$( $PSQL -d shoplite_smoke -qAtc 'SELECT stock FROM products WHERE id=1' )"

echo; echo "### 6. CORS 白名单"
echo "预检 Origin=http://127.0.0.1:8180 -> $(curl -s -o /dev/null -D - -X OPTIONS http://127.0.0.1:8000/api/products -H 'Origin: http://127.0.0.1:8180' -H 'Access-Control-Request-Method: GET' | grep -iE '^HTTP|^access-control-allow-origin' | tr -d '\r' | tr '\n' ' ')"
echo "实际请求 Origin=http://127.0.0.1:8180 -> $(curl -s -o /dev/null -D - http://127.0.0.1:8000/api/products -H 'Origin: http://127.0.0.1:8180' | grep -iE '^HTTP|^access-control-allow-origin' | tr -d '\r' | tr '\n' ' ')"
echo "陌生来源 Origin=http://evil.example -> $(curl -s -o /dev/null -D - http://127.0.0.1:8000/api/products -H 'Origin: http://evil.example' | grep -iE '^HTTP|^access-control-allow-origin' | tr -d '\r' | tr '\n' ' ')[无 allow-origin 头]"

echo; echo "### 7. 迁移一致性"
echo "alembic current -> $(python3 -m alembic -c api/alembic.ini current 2>&1 | grep -E '0002|head' | head -2 | tr '\n' ' ')"
echo "alembic check -> $(python3 -m alembic -c api/alembic.ini check 2>&1 | tail -1)"

echo; echo "### 8. 既有单测（sqlite + TestClient，不依赖 PostgreSQL）"
(cd api && env -u DATABASE_URL -u API_PORT -u EDGE_PORT python3 -m pytest tests -q -p no:cacheprovider 2>&1 | tail -1)

echo; echo "### 9. 数据库不可达 → /healthz 503（SKIP_MIGRATIONS=1，DATABASE_URL 指向端口 1）"
kill -TERM -"$BOOT" 2>/dev/null; sleep 1
DATABASE_URL="postgresql+psycopg://shoplite:shoplite@127.0.0.1:1/shoplite_smoke" API_PORT=8101 EDGE_PORT=8181 CORS_ORIGINS=http://127.0.0.1:8181 SKIP_MIGRATIONS=1 \
  setsid bash ops/boot.sh > "$WORK/boot_degraded.log" 2>&1 &
BOOT2=$!
for i in $(seq 1 80); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8101/healthz 2>/dev/null || true)
  [ "$code" = "503" ] && break
  sleep 0.25
done
echo "GET http://127.0.0.1:8101/healthz -> $(curl -s -w ' [http %{http_code} %{time_total}s]' http://127.0.0.1:8101/healthz)"
echo "GET http://127.0.0.1:8181/healthz -> $(curl -s -w ' [http %{http_code} %{time_total}s]' http://127.0.0.1:8181/healthz)"
kill -TERM -"$BOOT2" 2>/dev/null

$PSQL -d postgres -qAtc "DROP DATABASE IF EXISTS shoplite_smoke WITH (FORCE)"
rm -rf "$WORK"
echo; echo "### 冒烟结束"