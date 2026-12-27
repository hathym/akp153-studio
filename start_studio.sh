#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ -x ".venv/bin/python" ]]; then
    exec ".venv/bin/python" run.py "$@"
elif command -v python3 >/dev/null 2>&1; then
    exec python3 run.py "$@"
else
    echo "Error: python3 not found. Please install Python 3.11+." >&2
    exit 1
fi
