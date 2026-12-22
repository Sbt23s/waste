#!/usr/bin/env bash
# Mac / Linux launcher
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "Install Python 3.10-3.12"; exit 1; }
[ -d .venv ] || python3 -m venv .venv
[ -f .venv/.ready2 ] || { .venv/bin/pip install -r requirements.txt && touch .venv/.ready2; }
if [ ! -f frontend/dist/index.html ]; then
  command -v npm >/dev/null || { echo "Install Node.js LTS"; exit 1; }
  (cd frontend && npm install && npm run build)
fi
cd backend && ../.venv/bin/python -m uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}
