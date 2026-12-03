#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-8000}"
PYTHON_BIN="python3"
if [ -x ".venv/bin/python3" ]; then
  PYTHON_BIN=".venv/bin/python3"
fi

echo "Starting EcoLens at http://127.0.0.1:${PORT}"
exec "$PYTHON_BIN" -m uvicorn api.index:app --reload --host 127.0.0.1 --port "$PORT"
