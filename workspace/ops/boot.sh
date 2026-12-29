#!/usr/bin/env bash
# ShopLite 生产启动脚本（唯一入口）：
#   加载 deploy/prod.env → 启动 uvicorn(API) → 渲染 nginx 配置 → 启动 nginx 边缘网关
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# ---- 1. 加载 deploy/prod.env 里的生产默认值（调用方显式传入的环境变量优先）----
if [ -f deploy/prod.env ]; then
  while IFS='=' read -r key value; do
    case "$key" in ''|\#*) continue ;; esac
    if [ -z "${!key:-}" ]; then export "${key}=${value}"; fi
  done < deploy/prod.env
fi

API_PORT="${API_PORT:-8000}"
EDGE_PORT="${EDGE_PORT:-8080}"
RUN_DIR="${RUN_DIR:-$ROOT/run}"
mkdir -p "$RUN_DIR"/client_body "$RUN_DIR"/proxy_temp "$RUN_DIR"/fastcgi_temp "$RUN_DIR"/uwsgi_temp "$RUN_DIR"/scgi_temp

# ---- 2. 渲染 nginx 配置 ----
NGINX_CONF="$RUN_DIR/nginx.conf"
sed -e "s|__ROOT__|$ROOT|g" \
    -e "s|__RUN_DIR__|$RUN_DIR|g" \
    -e "s|__EDGE_PORT__|$EDGE_PORT|g" \
    -e "s|__API_PORT__|$API_PORT|g" \
    deploy/nginx.conf.template > "$NGINX_CONF"

# ---- 3. 启动 API（uvicorn）----
echo "[boot] starting api on 127.0.0.1:${API_PORT}"
python3 -m uvicorn main:app --app-dir "$ROOT/api" --host 127.0.0.1 --port "$API_PORT" &
API_PID=$!

# ---- 4. 启动 nginx 边缘网关（前台运行，由本脚本托管）----
echo "[boot] starting nginx on 0.0.0.0:${EDGE_PORT}"
nginx -p "$RUN_DIR" -c "$NGINX_CONF" -g "daemon off;" &
NGINX_PID=$!

cleanup() { kill "$API_PID" "$NGINX_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

# 任一进程退出则整个脚本退出（由外部进程管理器负责重启）
wait -n "$API_PID" "$NGINX_PID"