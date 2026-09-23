#!/usr/bin/env bash
# Run the backend (:8000) and the live dashboard (:5173) together. Ctrl-C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
trap 'kill 0' EXIT
.venv/bin/uvicorn app.main:app --app-dir backend --port 8000 &
npm --prefix dashboard run dev &
wait
