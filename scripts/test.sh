#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# 跨平台定位项目 venv 的 python。
# uv/venv 在 Linux/macOS 创建 .venv/bin/python，在 Windows 创建 .venv/Scripts/python(.exe)。
# 优先用项目 venv，其次 PATH 上的 python3/python。
PYTHON_BIN=""
for candidate in \
  "${ROOT_DIR}/.venv/bin/python" \
  "${ROOT_DIR}/.venv/Scripts/python.exe" \
  "${ROOT_DIR}/.venv/Scripts/python"; do
  if [ -x "${candidate}" ]; then
    PYTHON_BIN="${candidate}"
    break
  fi
done
if [ -z "${PYTHON_BIN}" ]; then
  PYTHON_BIN="$(command -v python3 || command -v python || true)"
fi

# Each service vendors its own `app` package and assumes pytest is run from
# the service root, so we cd into them sequentially. Root-level contract tests
# stay at ${ROOT_DIR}/tests.
PY_TEST_TARGETS=(
  ""                                # ROOT_DIR/tests
  "services/central-agent"
  "services/edge-agent"
  "services/console/backend"
  "services/central-edge-model-service"
)

for target in "${PY_TEST_TARGETS[@]}"; do
  if [ -z "${target}" ]; then
    target_dir="${ROOT_DIR}"
  else
    target_dir="${ROOT_DIR}/${target}"
  fi
  if [ ! -d "${target_dir}/tests" ]; then
    continue
  fi
  echo "==> pytest ${target_dir}/tests"
  ( cd "${target_dir}" && "${PYTHON_BIN}" -m pytest tests )
done

npm --prefix "${ROOT_DIR}/services/console/frontend" test -- --run
npm --prefix "${ROOT_DIR}/services/console/frontend" run build
