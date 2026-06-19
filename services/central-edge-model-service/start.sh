#!/bin/sh
set -eu

VLLM_HOST="${VLLM_HOST:-127.0.0.1}"
VLLM_PORT="${VLLM_PORT:-8000}"
MODEL_PATH="${MODEL_PATH:-/models/qwen3.5-0.8b}"
MODEL_NAME="${MODEL_NAME:-qwen3.5-0.8b}"
VLLM_BASE_URL="${VLLM_BASE_URL:-http://${VLLM_HOST}:${VLLM_PORT}}"
VLLM_GPU_MEMORY_UTILIZATION="${VLLM_GPU_MEMORY_UTILIZATION:-0.8}"
VLLM_MAX_MODEL_LEN="${VLLM_MAX_MODEL_LEN:-}"
VLLM_ENFORCE_EAGER="${VLLM_ENFORCE_EAGER:-}"
ENABLE_ADAPTERS="${ENABLE_ADAPTERS:-false}"
DEFAULT_ADAPTER="${DEFAULT_ADAPTER:-}"
DEFAULT_ADAPTER_PATH="${DEFAULT_ADAPTER_PATH:-}"
VLLM_MAX_LORA_RANK="${VLLM_MAX_LORA_RANK:-32}"
HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8090}"

export VLLM_BASE_URL

is_truthy() {
  case "$1" in
    true|TRUE|True|1|yes|YES|Yes|on|ON|On)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

set -- \
  vllm serve "${MODEL_PATH}" \
  --host "${VLLM_HOST}" \
  --port "${VLLM_PORT}" \
  --gpu-memory-utilization "${VLLM_GPU_MEMORY_UTILIZATION}" \
  --served-model-name "${MODEL_NAME}"

if [ -n "${VLLM_MAX_MODEL_LEN}" ]; then
  set -- "$@" --max-model-len "${VLLM_MAX_MODEL_LEN}"
fi

if is_truthy "${VLLM_ENFORCE_EAGER}"; then
  set -- "$@" --enforce-eager
fi

if [ "${ENABLE_ADAPTERS}" = "true" ]; then
  set -- "$@" --enable-lora --max-lora-rank "${VLLM_MAX_LORA_RANK}"
  if [ -n "${DEFAULT_ADAPTER}" ] && [ -n "${DEFAULT_ADAPTER_PATH}" ]; then
    set -- "$@" --lora-modules "${DEFAULT_ADAPTER}=${DEFAULT_ADAPTER_PATH}"
  fi
fi

"$@" &

VLLM_PID=$!

uvicorn app.main:app --host "${HOST}" --port "${PORT}" &

UVICORN_PID=$!

cleanup() {
  kill "${UVICORN_PID}" 2>/dev/null || true
  kill "${VLLM_PID}" 2>/dev/null || true
  wait "${UVICORN_PID}" 2>/dev/null || true
  wait "${VLLM_PID}" 2>/dev/null || true
}

trap cleanup EXIT INT TERM

while kill -0 "${VLLM_PID}" 2>/dev/null && kill -0 "${UVICORN_PID}" 2>/dev/null; do
  sleep 1
done

if ! kill -0 "${VLLM_PID}" 2>/dev/null; then
  wait "${VLLM_PID}"
fi

wait "${UVICORN_PID}"
