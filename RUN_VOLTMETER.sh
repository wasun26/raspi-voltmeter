#!/bin/bash
# Start the GUI with the Python interpreter from this project's virtualenv.

set -u

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VENV_PYTHON="$PROJECT_DIR/.venv/bin/python"
LOG_FILE="$PROJECT_DIR/launcher.log"

if [ ! -x "$VENV_PYTHON" ]; then
    MESSAGE="Virtual environment not found. Run: bash $PROJECT_DIR/setup.sh"
    if command -v notify-send >/dev/null 2>&1; then
        notify-send "Piezoelectric Monitor" "$MESSAGE"
    fi
    echo "$MESSAGE" >&2
    exit 1
fi

cd "$PROJECT_DIR" || exit 1

if MESSAGE=$(GIT_TERMINAL_PROMPT=0 "$VENV_PYTHON" -m app_update 2>>"$LOG_FILE") &&
    [ -n "$MESSAGE" ]; then
    printf '%s\n' "$MESSAGE" | tee -a "$LOG_FILE"
    if ! command -v notify-send >/dev/null 2>&1 ||
        ! notify-send -- "Piezoelectric Monitor" "$MESSAGE" >>"$LOG_FILE" 2>&1; then
        export VOLTMETER_STARTUP_UPDATE="$MESSAGE"
    fi
fi

exec "$VENV_PYTHON" "$PROJECT_DIR/main.py" >>"$LOG_FILE" 2>&1
