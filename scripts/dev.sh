#!/usr/bin/env bash
# One-command local dev: backend on :8000, frontend (Vite + HMR) on :5173.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -d frontend/node_modules ]; then
  (cd frontend && npm install)
fi

(cd backend && python -m uvicorn app.main:app --reload --port 8000) &
BACK_PID=$!
trap 'kill $BACK_PID 2>/dev/null' EXIT

(cd frontend && npm run dev)
