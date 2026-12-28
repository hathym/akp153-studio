#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

has_py312() {
    "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1
}

if [[ -x ".venv/bin/python" ]] && has_py312 ".venv/bin/python"; then
    exec ".venv/bin/python" "$SCRIPT_DIR/run.py" "$@"
elif command -v uv >/dev/null 2>&1; then
    exec uv run python "$SCRIPT_DIR/run.py" "$@"
elif command -v python3 >/dev/null 2>&1 && has_py312 "python3"; then
    exec python3 "$SCRIPT_DIR/run.py" "$@"
else
    echo "Error: uv or Python 3.12+ not found. Install uv (https://docs.astral.sh/uv/) or Python 3.12+." >&2
    exit 1
fi
