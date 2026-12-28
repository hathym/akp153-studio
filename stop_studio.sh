#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="8765"

if [[ "${1:-}" == "--port" && -n "${2:-}" ]]; then
    PORT="$2"
elif [[ -n "${1:-}" && "${1:-}" =~ ^[0-9]+$ ]]; then
    PORT="$1"
fi

PIDS=""

add_pid() {
    local pid="$1"
    if [[ "$pid" =~ ^[0-9]+$ && "$pid" -ne "$$" && "$pid" -ne "${PPID:-0}" ]]; then
        case " $PIDS " in
            *" $pid "*) ;;
            *) PIDS="$PIDS $pid" ;;
        esac
    fi
}

# 1. Match processes running this repo's run.py (absolute or relative in SCRIPT_DIR) or standalone AKP153Studio binary
if command -v ps >/dev/null 2>&1; then
    while read -r pid comm cmd; do
        [[ -z "${pid:-}" ]] && continue
        if [[ "$cmd" == *"$SCRIPT_DIR/run.py"* ]]; then
            add_pid "$pid"
        elif [[ "$comm" == "AKP153Studio" || "$comm" == "akp153-studio" ]]; then
            add_pid "$pid"
        elif [[ "$cmd" == *" run.py"* || "$cmd" == *"run.py" ]]; then
            cwd="$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)"
            if [[ "$cwd" == "$SCRIPT_DIR" ]]; then
                add_pid "$pid"
            fi
        fi
    done < <(ps -eo pid=,comm=,args= 2>/dev/null || true)
fi

# 2. Match listener on the configured Studio port if it belongs to AKP153 Studio / Python run.py
if command -v lsof >/dev/null 2>&1; then
    while read -r pid; do
        [[ -z "${pid:-}" ]] && continue
        cmdline="$(ps -p "$pid" -o args= 2>/dev/null || true)"
        if [[ "$cmdline" == *"run.py"* ]] || [[ "$cmdline" == *"AKP153Studio"* ]]; then
            add_pid "$pid"
        fi
    done < <(lsof -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null || true)
elif command -v ss >/dev/null 2>&1; then
    while read -r pid; do
        [[ -z "${pid:-}" ]] && continue
        cmdline="$(ps -p "$pid" -o args= 2>/dev/null || true)"
        if [[ "$cmdline" == *"run.py"* ]] || [[ "$cmdline" == *"AKP153Studio"* ]]; then
            add_pid "$pid"
        fi
    done < <(ss -tlnp "sport = :$PORT" 2>/dev/null | sed -n 's/.*pid=\([0-9][0-9]*\).*/\1/p' | sort -u || true)
fi

if [[ -z "${PIDS// /}" ]]; then
    echo "AKP153 Studio is not running (checked port $PORT)."
    exit 0
fi

for pid in $PIDS; do
    echo "Stopping AKP153 Studio (PID $pid)..."
    kill -TERM "$pid" 2>/dev/null || true
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
        if ! kill -0 "$pid" 2>/dev/null; then
            break
        fi
        sleep 0.15
    done
    if kill -0 "$pid" 2>/dev/null; then
        kill -KILL "$pid" 2>/dev/null || true
    fi
done

echo "AKP153 Studio stopped."
