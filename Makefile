# ContextAI — Makefile
#
# Targets:
#   make dev     start backend + frontend (one command)
#   make stop    kill running services
#   make clean   remove venv and local data
#   make lint    run ruff linter over backend source
#   make help    show this message

.PHONY: dev stop clean lint help

# ── Primary target ────────────────────────────────────────────

dev:
	@./run.sh

# ── Utility targets ───────────────────────────────────────────

stop:
	@echo "Stopping ContextAI services..."
	@pkill -f "uvicorn app.main:app"   2>/dev/null && echo "  ✓ Backend stopped"  || echo "  – Backend was not running"
	@pkill -f "http.server 3000"       2>/dev/null && echo "  ✓ Frontend stopped" || echo "  – Frontend was not running"

clean:
	@echo "Cleaning virtual environment and local data..."
	@rm -rf backend/.venv
	@rm -rf backend/data
	@echo "  ✓ Done. Run 'make dev' to start fresh."

lint:
	@if [ -f backend/.venv/bin/ruff ]; then \
	    backend/.venv/bin/ruff check backend/app; \
	elif command -v ruff >/dev/null 2>&1; then \
	    ruff check backend/app; \
	else \
	    echo "ruff not installed. Run: pip install ruff"; \
	fi

help:
	@echo ""
	@echo "  ContextAI — available make targets"
	@echo ""
	@echo "    make dev     Start backend + frontend (one command)"
	@echo "    make stop    Kill running services"
	@echo "    make clean   Remove .venv and data/, start fresh"
	@echo "    make lint    Run ruff linter over backend source"
	@echo "    make help    Show this message"
	@echo ""
