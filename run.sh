#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
umask 077
PORT="${CONTEXTAI_PORT:-8011}"
if [[ ! -x backend/.venv/bin/python ]]; then
  python3 -m venv backend/.venv
  backend/.venv/bin/python -m pip install -r backend/requirements.txt
fi
echo "ContextAI · http://127.0.0.1:$PORT · Ctrl+C to stop"
cd backend
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" --no-access-log
