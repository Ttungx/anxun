#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

# 默认值
MULTI_EDGE=false
BACKEND_ONLY=false

# 解析参数
args=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    -m|--multi-edge)
      MULTI_EDGE=true
      shift
      ;;
    --backend-only)
      BACKEND_ONLY=true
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

should_run_up=false
if [ "${#args[@]}" -eq 0 ] || [ "${args[0]}" = "up" ] || [[ "${args[0]}" == -* ]]; then
  should_run_up=true
fi

if [ "$should_run_up" = true ]; then
  cleanup_cmd=("${cmd[@]}" down --remove-orphans)
  "${cleanup_cmd[@]}" >/dev/null 2>&1 || true
  stale_containers="$(docker ps -aq --filter label=com.docker.compose.project=anxun)"
  if [ -n "${stale_containers}" ]; then
    docker rm -f ${stale_containers} >/dev/null 2>&1 || true
    remaining_containers="$(docker ps -aq --filter label=com.docker.compose.project=anxun)"
    if [ -n "${remaining_containers}" ]; then
      {
        echo "Docker still reports stale Compose containers after cleanup:"
        docker ps -a --filter label=com.docker.compose.project=anxun --format '  {{.ID}} {{.Names}} {{.Status}}'
        echo
        echo "This usually means Docker metadata is corrupted: docker ps can see a container, but docker rm/inspect cannot remove it."
        echo "Restart Docker and retry; if it persists, move the broken project container metadata out of /var/lib/docker/containers."
      } >&2
      exit 1
    fi
  fi
fi

backend_services=()
if [ "$BACKEND_ONLY" = true ]; then
  backend_services=(
    central-edge-model-service
    svm-filter-service
    edge-agent
    central-agent
  )
  if [ "$MULTI_EDGE" = true ]; then
    backend_services+=(
      edge-agent-edge2
      edge-agent-edge3
    )
  fi
fi

if [ "${#args[@]}" -eq 0 ]; then
  cmd+=(up --build)
elif [[ "${args[0]}" == -* ]]; then
  cmd+=(up --build "${args[@]}")
else
  cmd+=("${args[@]}")
fi

if [ "${#backend_services[@]}" -gt 0 ]; then
  cmd+=("${backend_services[@]}")
fi

exec "${cmd[@]}"
