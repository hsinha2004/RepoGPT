.PHONY: setup doctor dev up down logs ps models seed test test-backend test-frontend e2e lint fmt typecheck gen-api lock eval eval-report eval-reviews build prod-up backup restore ollama-pull clean

PYTHON ?= python
NPM ?= npm

setup:
	$(PYTHON) scripts/generate_secrets.py
	-pre-commit install

doctor:
	$(PYTHON) scripts/doctor.py

dev:
	docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f

ps:
	docker compose ps

models:
	docker compose exec api python -m app.scripts.download_models

seed:
	docker compose exec api python -m app.scripts.seed

test: test-backend test-frontend

test-backend:
	cd backend && $(PYTHON) -m pytest tests -v --cov=app --cov-report=term-missing

test-frontend:
	cd frontend && $(NPM) test

e2e:
	cd frontend && $(NPM) run test:e2e

lint:
	cd backend && $(PYTHON) -m ruff check app tests
	cd frontend && $(NPM) run lint

fmt:
	cd backend && $(PYTHON) -m ruff format app tests
	cd frontend && $(NPM) run format

typecheck:
	cd backend && $(PYTHON) -m mypy app
	cd frontend && $(NPM) run typecheck

# Uses the pinned versions CI uses; any other FastAPI version writes a slightly different schema.
gen-api:
	uv run --no-project --python 3.12 --with-requirements backend/requirements.txt python scripts/export_openapi.py
	cd frontend && $(NPM) run gen:api

# Re-pin backend dependencies after editing backend/pyproject.toml.
lock:
	cd backend && uv pip compile pyproject.toml --extra dev --universal --python-version 3.12 -o requirements.txt

# Benchmarks run in the api container, which has the indexes and ./eval (read-only there).
# Usage: make eval REPO_ID=<TaskFlow's id>, then make eval-report.
eval:
	docker compose exec api python -m app.services.eval.cli run --benchmark eval/benchmarks/sample_repo.yaml --strategies all --repo-id $(REPO_ID) --out /tmp/eval-results

eval-report:
	docker compose exec api python -m app.services.eval.cli report --out /tmp/eval-report
	docker compose cp api:/tmp/eval-report/. docs/report/results/

eval-reviews:
	docker compose exec api python -m app.services.eval.cli reviews --repo-id $(REPO_ID)

build:
	docker compose build

prod-up:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d

backup:
	bash deploy/backup.sh

restore:
	bash deploy/restore.sh $(BACKUP)

ollama-pull:
	docker compose exec ollama ollama pull qwen2.5-coder:7b-instruct

clean:
	@echo "Cleaning caches and artifacts..."
	-rm -rf backend/.pytest_cache backend/.mypy_cache backend/.ruff_cache backend/htmlcov backend/.coverage
	-rm -rf frontend/dist frontend/node_modules/.vite
	@echo "Clean complete."
