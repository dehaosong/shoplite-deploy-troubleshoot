#!/usr/bin/env bash
# 构建前端静态产物：web/node_modules → web/dist（需要 Node.js 18+ 与网络）
# 交付包里的 web/dist 已是 CI 用本脚本构建好的产物；只有改了 web/ 源码才需要重新执行。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/web"
npm ci --no-audit --no-fund
npm run build
echo "[build-web] dist 已生成：$ROOT/web/dist"
