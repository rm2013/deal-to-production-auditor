PYTHON ?= python3
PORT ?= 8000
# Default to the offline deterministic mock; use `make run MOCK_MODE=false` for live SubQ.
MOCK_MODE ?= true
VENV := .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.PHONY: setup seed-data check-data frontend-build run test eval dev-frontend docker-build

$(VENV)/bin/python:
	$(PYTHON) -m venv $(VENV)

setup: $(VENV)/bin/python
	@$(PY) -c "import sys; assert sys.version_info >= (3, 11), 'Python 3.11+ is required (found %s)' % sys.version.split()[0]"
	@$(PIP) install -q --upgrade pip
	@$(PIP) install -q -r requirements.txt
	@cd frontend && npm ci --silent
	@echo "Setup complete: Python dependencies and frontend packages installed (MOCK_MODE=true needs no API keys)."

seed-data:
	$(PY) scripts/seed_data.py

# Regenerate the vault, golden dataset and audit seed in memory and compare
# them against the committed files and backend/data/SHA256SUMS.
check-data:
	$(PY) scripts/seed_data.py --check

frontend-build:
	@cd frontend && npm run build

run: frontend-build
	MOCK_MODE=$(MOCK_MODE) $(PY) -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port $(PORT)

test:
	$(PY) -m pytest
	node --test frontend/src/logic.test.js

eval:
	MOCK_MODE=$(MOCK_MODE) PYTHONPATH=backend $(PY) -m app.evals.eval_runner

dev-frontend:
	@cd frontend && npm run dev

docker-build:
	docker build -t deal-to-production-auditor .
