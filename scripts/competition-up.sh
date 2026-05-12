#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

MULTI_EDGE=false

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
  -f docker-compose.competition.yml
)

if [ "$MULTI_EDGE" = true ]; then
  cmd+=(--profile multi-edge)
  export EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}'
fi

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

cmd+=(up "${args[@]}")

exec "${cmd[@]}"
