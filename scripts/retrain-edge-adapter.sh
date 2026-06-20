#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"

if [ ! -x "${PYTHON_BIN}" ]; then
  PYTHON_BIN="$(command -v python3)"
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
