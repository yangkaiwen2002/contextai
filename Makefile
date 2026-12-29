.PHONY: dev setup test lint
dev:
	@./run.sh
setup:
	python3 -m venv backend/.venv
	backend/.venv/bin/python -m pip install -r backend/requirements.txt pytest ruff
test:
	PYTHONPATH=backend backend/.venv/bin/python -m pytest -q tests
lint:
	backend/.venv/bin/ruff check backend/app tests
	node --check frontend/script.js
	node --check frontend/reader.js
	node --check frontend/overview.js
	node --check frontend/followup.js
