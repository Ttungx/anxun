#!/bin/sh
set -eu

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8091}"

exec uvicorn app.main:app --host "${HOST}" --port "${PORT}"
