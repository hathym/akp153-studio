#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ -x ".venv/bin/python" ]]; then
    exec ".venv/bin/python" run.py "$@"
elif command -v uv >/dev/null 2>&1; then
    exec uv run python run.py "$@"
elif command -v python3 >/dev/null 2>&1; then
    exec python3 run.py "$@"
else
    echo "Error: uv or python3 not found. Please install uv (https://docs.astral.sh/uv/) or Python 3.12+." >&2
    exit 1
fi
