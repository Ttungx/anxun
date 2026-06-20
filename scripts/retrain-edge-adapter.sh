#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# 跨平台定位项目 venv 的 python（同 test.sh）。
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

DEFAULT_PREPARED_DIR="${ROOT_DIR}/training/train/edge_trafficllm_vllm/data/human_corrections"
DEFAULT_TRAIN_FILE="${DEFAULT_PREPARED_DIR}/train.jsonl"
DEFAULT_EVAL_FILE="${DEFAULT_PREPARED_DIR}/eval.jsonl"
DEFAULT_OUTPUT_DIR="${ROOT_DIR}/training/train/edge_trafficllm_vllm/artifacts/human-corrections-adapter"

TRAIN_FILE="${TRAIN_FILE:-${DEFAULT_TRAIN_FILE}}"
EVAL_FILE="${EVAL_FILE:-${DEFAULT_EVAL_FILE}}"
OUTPUT_DIR="${OUTPUT_DIR:-${DEFAULT_OUTPUT_DIR}}"

exec "${PYTHON_BIN}" \
  "${ROOT_DIR}/training/train/edge_trafficllm_vllm/scripts/train_edge_adapter.py" \
  --train-file "${TRAIN_FILE}" \
  --validation-file "${EVAL_FILE}" \
  --output-dir "${OUTPUT_DIR}" \
  "$@"
