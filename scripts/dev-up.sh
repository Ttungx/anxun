#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

# 默认值
MULTI_EDGE=false
BACKEND_ONLY=false
FAST=false
INFRA_ONLY=false
RESET=false

usage() {
  cat <<'EOF'
Usage: ./scripts/dev-up.sh [options] [docker compose args...]

Development defaults keep stable infrastructure services running and only
recreate the services that are commonly edited during development.

Options:
  -m, --multi-edge   Enable multi-edge profile and edge2/edge3 services
      --backend-only Start backend development services only
      --fast         Run compose up without --build
      --infra        Start only stable infrastructure services
      --reset        Stop/remove the compose project before starting
  -h, --help         Show this help

Examples:
  ./scripts/dev-up.sh --infra
  ./scripts/dev-up.sh -m
  ./scripts/dev-up.sh -m -d
  ./scripts/dev-up.sh --reset -m
  ./scripts/dev-up.sh config --services
EOF
}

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
    --fast)
      FAST=true
      shift
      ;;
    --infra|--stable)
      INFRA_ONLY=true
      shift
      ;;
    --reset)
      RESET=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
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

if [ "$should_run_up" = true ] && [ "$RESET" = true ] && [ "${DEV_UP_PRINT_CMD:-}" != "1" ]; then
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

stable_services=(
  central-edge-model-service
  svm-filter-service
)

backend_dev_services=(
  edge-agent
  central-agent
)

if [ "$MULTI_EDGE" = true ]; then
  backend_dev_services+=(
    edge-agent-edge2
    edge-agent-edge3
  )
fi

frontend_dev_services=(
  console
  console-frontend-dev
)

selected_services=()
if [ "$should_run_up" = true ]; then
  if [ "$INFRA_ONLY" = true ]; then
    selected_services=("${stable_services[@]}")
  elif [ "$BACKEND_ONLY" = true ]; then
    selected_services=("${backend_dev_services[@]}")
  else
    selected_services=(
      "${backend_dev_services[@]}"
      "${frontend_dev_services[@]}"
    )
  fi
fi

if [ "${#args[@]}" -eq 0 ]; then
  if [ "$FAST" = true ]; then
    cmd+=(up)
  else
    cmd+=(up --build)
  fi
elif [[ "${args[0]}" == -* ]]; then
  if [ "$FAST" = true ]; then
    cmd+=(up "${args[@]}")
  else
    cmd+=(up --build "${args[@]}")
  fi
else
  cmd+=("${args[@]}")
fi

if [ "$should_run_up" = true ] && [ "$INFRA_ONLY" = false ] && [ "$RESET" = false ]; then
  cmd+=(--no-deps)
fi

if [ "${#selected_services[@]}" -gt 0 ]; then
  cmd+=("${selected_services[@]}")
fi

if [ "${DEV_UP_PRINT_CMD:-}" = "1" ]; then
  printf '%q ' "${cmd[@]}"
  printf '\n'
  exit 0
fi

exec "${cmd[@]}"
