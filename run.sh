#!/usr/bin/env bash
# run.sh — One-command startup for ContextAI
#
# Usage:  ./run.sh
#
# What it does:
#   1. Verifies Python 3.11+
#   2. Creates backend/.env from .env.example if missing
#   3. Creates backend/.venv if missing
#   4. Installs / skips dependencies (uses a checksum sentinel)
#   5. Starts the FastAPI backend on :8000
#   6. Waits until the backend is healthy
#   7. Serves the frontend on :3000
#   8. Opens the browser
#   9. Cleans up both processes on Ctrl+C

set -euo pipefail

# ── Terminal colours ──────────────────────────────────────────
RESET='\033[0m'
BOLD='\033[1m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
DIM='\033[2m'

step() { echo -e "\n${CYAN}${BOLD}▶${RESET}  $*"; }
ok()   { echo -e "  ${GREEN}${BOLD}✓${RESET}  $*"; }
warn() { echo -e "  ${YELLOW}${BOLD}!${RESET}  $*"; }
die()  { echo -e "\n  ${RED}${BOLD}✗  ERROR:${RESET}  $*\n"; exit 1; }

# ── Banner ────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}${CYAN}  ┌─────────────────────────────────────────┐${RESET}"
echo -e "${BOLD}${CYAN}  │         ContextAI  v3                   │${RESET}"
echo -e "${BOLD}${CYAN}  │  Agent reasoning · Hybrid retrieval     │${RESET}"
echo -e "${BOLD}${CYAN}  └─────────────────────────────────────────┘${RESET}"
echo ""

# ── Resolve paths ─────────────────────────────────────────────
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
VENV="$BACKEND/.venv"
ENV_FILE="$BACKEND/.env"
ENV_EXAMPLE="$BACKEND/.env.example"
REQS="$BACKEND/requirements.txt"

# ── 1. Python version check ───────────────────────────────────
step "Checking Python..."
if ! command -v python3 &>/dev/null; then
    die "python3 not found. Install Python 3.11+ from https://python.org"
fi

PYTHON_VER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
PYTHON_MAJOR=$(python3 -c 'import sys; print(sys.version_info.major)')
PYTHON_MINOR=$(python3 -c 'import sys; print(sys.version_info.minor)')

if [ "$PYTHON_MAJOR" -lt 3 ] || { [ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 11 ]; }; then
    die "Python 3.11+ required, found $PYTHON_VER"
fi
ok "Python $PYTHON_VER"

# ── 2. .env setup ─────────────────────────────────────────────
step "Checking environment config..."

if [ ! -f "$ENV_FILE" ]; then
    cp "$ENV_EXAMPLE" "$ENV_FILE"
    echo ""
    echo -e "  ${YELLOW}${BOLD}ACTION REQUIRED${RESET}"
    echo -e "  ${DIM}backend/.env was created from .env.example.${RESET}"
    echo -e "  Open ${BOLD}backend/.env${RESET} and set your Anthropic API key:"
    echo ""
    echo -e "    ${BOLD}ANTHROPIC_API_KEY=sk-ant-...${RESET}"
    echo ""
    echo -e "  Get a free key at: ${BOLD}https://console.anthropic.com${RESET}"
    echo ""
    exit 0
fi

if grep -q "your_anthropic_api_key_here" "$ENV_FILE" 2>/dev/null; then
    die "ANTHROPIC_API_KEY is still the placeholder value.\n\n    Edit ${BOLD}backend/.env${RESET} and set:  ANTHROPIC_API_KEY=sk-ant-...\n    Get a key at: https://console.anthropic.com"
fi

ok ".env ready"

# ── 3. Virtual environment ────────────────────────────────────
step "Checking virtual environment..."

if [ ! -d "$VENV" ]; then
    echo -e "  ${DIM}Creating backend/.venv ...${RESET}"
    python3 -m venv "$VENV"
    ok "Virtual environment created"
else
    ok "Virtual environment exists"
fi

PYTHON="$VENV/bin/python"
PIP="$VENV/bin/pip"

# ── 4. Dependencies ───────────────────────────────────────────
# Use a checksum sentinel so pip only runs when requirements.txt changes.
step "Checking dependencies..."

CHECKSUM=$(md5 -q "$REQS" 2>/dev/null || md5sum "$REQS" 2>/dev/null | awk '{print $1}')
SENTINEL="$VENV/.deps_${CHECKSUM}"

if [ ! -f "$SENTINEL" ]; then
    echo -e "  ${DIM}Installing from requirements.txt (this takes ~1 min the first time)...${RESET}"
    "$PIP" install --quiet --upgrade pip
    "$PIP" install --quiet -r "$REQS"
    rm -f "$VENV"/.deps_*
    touch "$SENTINEL"
    ok "Dependencies installed"
else
    ok "Dependencies up to date (requirements.txt unchanged)"
fi

# ── 5. Port availability check ────────────────────────────────
for PORT in 8000 3000; do
    if lsof -ti:"$PORT" &>/dev/null; then
        warn "Port $PORT is already in use — killing existing process"
        lsof -ti:"$PORT" | xargs kill -9 2>/dev/null || true
        sleep 0.5
    fi
done

# ── 6. Start backend ──────────────────────────────────────────
step "Starting backend..."

cd "$BACKEND"
"$VENV/bin/uvicorn" app.main:app \
    --host 127.0.0.1 \
    --port 8000 \
    --log-level warning \
    &
BACKEND_PID=$!
cd "$ROOT"

# Wait until /health responds (up to 20 s)
echo -e "  ${DIM}Waiting for backend to be healthy...${RESET}"
TRIES=0
until curl -sf http://127.0.0.1:8000/health >/dev/null 2>&1; do
    sleep 0.5
    TRIES=$((TRIES + 1))
    if [ $TRIES -gt 40 ]; then
        kill "$BACKEND_PID" 2>/dev/null || true
        die "Backend did not become healthy within 20 s. Check for errors above."
    fi
done
ok "Backend healthy  →  http://localhost:8000"

# ── 7. Start frontend server ──────────────────────────────────
step "Starting frontend server..."

"$PYTHON" -m http.server 3000 \
    --directory "$FRONTEND" \
    --bind 127.0.0.1 \
    >/dev/null 2>&1 &
FRONTEND_PID=$!
sleep 0.3
ok "Frontend ready   →  http://localhost:3000"

# ── 8. Open browser ───────────────────────────────────────────
sleep 0.2
open "http://localhost:3000" 2>/dev/null || true

# ── 9. Running summary ────────────────────────────────────────
echo ""
echo -e "  ${BOLD}${GREEN}ContextAI is running${RESET}"
echo -e "  ${DIM}────────────────────────────────────────${RESET}"
echo -e "  Frontend   ${BOLD}http://localhost:3000${RESET}"
echo -e "  Backend    ${BOLD}http://localhost:8000${RESET}"
echo -e "  API docs   ${BOLD}http://localhost:8000/docs${RESET}"
echo -e "  Metrics    ${BOLD}http://localhost:8000/api/metrics${RESET}"
echo -e "  ${DIM}────────────────────────────────────────${RESET}"
echo -e "  Press ${BOLD}Ctrl+C${RESET} to stop."
echo ""

# ── 10. Cleanup on exit ───────────────────────────────────────
cleanup() {
    echo ""
    echo -e "  ${DIM}Shutting down...${RESET}"
    kill "$BACKEND_PID"  2>/dev/null || true
    kill "$FRONTEND_PID" 2>/dev/null || true
    echo -e "  ${GREEN}${BOLD}✓${RESET}  Stopped. Goodbye."
    echo ""
}
trap cleanup INT TERM

# Keep the script alive until the backend exits.
wait "$BACKEND_PID" || true
