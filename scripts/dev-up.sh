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
  export EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}'
fi

if [ "${#args[@]}" -eq 0 ]; then
  cmd+=(up)
elif [[ "${args[0]}" == -* ]]; then
  cmd+=(up "${args[@]}")
else
  cmd+=("${args[@]}")
fi

exec "${cmd[@]}"
