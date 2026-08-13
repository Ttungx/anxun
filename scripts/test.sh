#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# 跨平台定位项目 venv 的 python。
# uv/venv 在 Linux/macOS 创建 .venv/bin/python，在 Windows 创建 .venv/Scripts/python(.exe)。
# WSL 下不能调用 Windows venv，否则子进程里的 bash/python3 路径会退化成 Windows 语义。
# 优先用当前 OS 可执行的项目 venv，其次 PATH 上的 python3/python。
PYTHON_BIN="${PYTHON_BIN:-}"
PYTHON_CANDIDATES=("${ROOT_DIR}/.venv/bin/python")
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    PYTHON_CANDIDATES+=(
      "${ROOT_DIR}/.venv/Scripts/python.exe"
      "${ROOT_DIR}/.venv/Scripts/python"
    )
    ;;
esac
if [ -z "${PYTHON_BIN}" ]; then
  for candidate in "${PYTHON_CANDIDATES[@]}"; do
    if [ -x "${candidate}" ]; then
      PYTHON_BIN="${candidate}"
      break
    fi
  done
fi
if [ -n "${PYTHON_BIN}" ]; then
  if [ ! -x "${PYTHON_BIN}" ]; then
    echo "Configured PYTHON_BIN is not executable: ${PYTHON_BIN}" >&2
    exit 1
  fi
  PYTHON_BIN="$(cd "$(dirname "${PYTHON_BIN}")" && pwd)/$(basename "${PYTHON_BIN}")"
fi
if [ -z "${PYTHON_BIN}" ]; then
  PYTHON_BIN="$(command -v python3 || command -v python || true)"
fi

echo "==> MS-00 System Scenario v0"
"${PYTHON_BIN}" "${ROOT_DIR}/tests/system_scenarios/test_ms00_baseline.py" \
  --output "${ROOT_DIR}/docs/exec-plans/validation/ms00-ss0-report.json"

# Each service vendors its own `app` package and assumes pytest is run from
# the service root, so we cd into them sequentially. Root-level contract tests
# stay at ${ROOT_DIR}/tests.
PY_TEST_TARGETS=(
  ""                                # ROOT_DIR/tests
  "services/central-agent"
  "services/edge-agent"
  "services/svm-filter-service"
  "services/console/backend"
  "services/central-edge-model-service"
  "services/central-edge-seqcls-service"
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
