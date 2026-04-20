#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

cmd=(
  docker compose
  -f docker-compose.yml
  -f docker-compose.dev.yml
)

if [ "$#" -eq 0 ]; then
  cmd+=(up)
elif [[ "${1}" == -* ]]; then
  cmd+=(up "$@")
else
  cmd+=("$@")
fi

exec "${cmd[@]}"
