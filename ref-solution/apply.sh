#!/usr/bin/env bash
# 应用参考解（6 处修复，见 ref-solution/README.md）
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
git apply ref-solution/solution.patch
echo "[ref-solution] applied: now run the verifier (see TASK.md §6)"
