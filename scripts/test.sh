#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"

if [ ! -x "${PYTHON_BIN}" ]; then
  PYTHON_BIN="$(command -v python3)"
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
