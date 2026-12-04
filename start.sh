#!/bin/sh
# Starts Inferra and opens it in your browser. It needs uv: https://docs.astral.sh/uv/getting-started/installation/
cd "$(dirname "$0")" || exit 1
if ! command -v uv >/dev/null 2>&1; then
  echo "Inferra needs uv. Install it from https://docs.astral.sh/uv/getting-started/installation/ and start this again."
  exit 1
fi
exec uv run inferra "$@"
