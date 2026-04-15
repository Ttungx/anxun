#!/usr/bin/env bash
# Fetch the pinned llama-server artifact for reproducible builds.
# Run this script from the repo root before `docker build`.
# The tarball is stored as llm-service/llama-server.tar.gz and
# is committed to git so that clean-checkout builds work without
# network access to GitHub.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LOCK_FILE="${SCRIPT_DIR}/llama-server.lock"
TARGET="${SCRIPT_DIR}/llama-server.tar.gz"

# Read pinned values from lock file
URL=""
SHA256=""
while IFS='=' read -r key value; do
    case "$key" in
        url) URL="$value" ;;
        sha256) SHA256="$value" ;;
    esac
done < "$LOCK_FILE"

if [ -z "$URL" ] || [ -z "$SHA256" ]; then
    echo "ERROR: lock file ${LOCK_FILE} must contain url= and sha256=" >&2
    exit 1
fi

if [ -f "$TARGET" ]; then
    echo "Verifying existing ${TARGET} ..."
    if echo "${SHA256}  ${TARGET}" | sha256sum -c -; then
        echo "Already up to date."
        exit 0
    fi
    echo "Checksum mismatch, re-downloading."
    rm -f "$TARGET"
fi

echo "Downloading ${URL} ..."
curl -fsSL "$URL" -o "$TARGET"

echo "Verifying checksum ..."
echo "${SHA256}  ${TARGET}" | sha256sum -c -

echo "Done: ${TARGET}"
