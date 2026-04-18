#!/bin/sh
set -eu

VLLM_HOST="${VLLM_HOST:-127.0.0.1}"
VLLM_PORT="${VLLM_PORT:-8000}"
MODEL_PATH="${MODEL_PATH:-/models/qwen3.5-0.8b}"
MODEL_NAME="${MODEL_NAME:-qwen3.5-0.8b}"
VLLM_BASE_URL="${VLLM_BASE_URL:-http://${VLLM_HOST}:${VLLM_PORT}}"

export VLLM_BASE_URL

python -m vllm.entrypoints.openai.api_server \
  --host "${VLLM_HOST}" \
  --port "${VLLM_PORT}" \
  --model "${MODEL_PATH}" \
  --served-model-name "${MODEL_NAME}" &

VLLM_PID=$!

cleanup() {
  kill "${VLLM_PID}" 2>/dev/null || true
}

trap cleanup EXIT INT TERM

exec uvicorn app.main:app --host 0.0.0.0 --port 8090
