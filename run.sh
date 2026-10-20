#!/usr/bin/env bash
set -euo pipefail

# Resolve the project directory so the script works from anywhere.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

# Create an isolated virtual environment on first use.
if [ ! -x ".venv/bin/python" ]; then
    echo "Creating virtual environment in .venv ..."
    python3 -m venv .venv
fi

# Install dependencies only when PySide6 is missing (offline after first run).
if ! .venv/bin/python -c "import PySide6" >/dev/null 2>&1; then
    echo "Installing dependencies from requirements.txt ..."
    .venv/bin/pip install -r requirements.txt
fi

exec .venv/bin/python -m pocketlog "$@"
