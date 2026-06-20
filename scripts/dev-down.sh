#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

# 默认值
MULTI_EDGE=false

# 解析参数
args=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    -m|--multi-edge)
      MULTI_EDGE=true
      shift
      ;;
    *)
      args+=("$1")
      shift
      ;;
  esac
done

cmd=(
  docker compose
  -f docker-compose.yml
  -f docker-compose.dev.yml
)

if [ "$MULTI_EDGE" = true ]; then
  cmd+=(--profile multi-edge)
fi

cmd+=(down "${args[@]}")

exec "${cmd[@]}"
