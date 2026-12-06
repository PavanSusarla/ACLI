.PHONY: help install infra-up infra-down migrate backend worker web test test-backend test-web lint typecheck web-build security-check fmt clean

help:
	@echo "ACLI - Agentic Communication & Lead Intelligence Platform"
	@echo ""
	@echo "Targets:"
	@echo "  install        Install locked Python and Node dependencies"
	@echo "  infra-up       Start local infrastructure (postgres, redis, temporal)"
	@echo "  infra-down     Stop local infrastructure"
	@echo "  migrate        Run Alembic migrations to head"
	@echo "  backend        Start the FastAPI API"
	@echo "  worker         Start the background workers"
	@echo "  web            Start the Next.js frontend"
	@echo "  test           Run all tests"
	@echo "  test-backend   Run backend pytest suite"
	@echo "  test-web       Run frontend Playwright tests"
	@echo "  lint           Run Ruff and Mypy"
	@echo "  typecheck      Check frontend TypeScript"
	@echo "  fmt            Format code"
	@echo "  clean          Remove build artifacts"

install:
	uv sync --locked --extra dev
	cd apps/web && npm ci

infra-up:
	docker compose up -d postgres redis temporal

infra-down:
	docker compose down

migrate:
	uv run --locked --no-sync python -m alembic upgrade head

backend:
	uv run --locked --no-sync python -m uvicorn apps.api.main:app --reload --host 0.0.0.0 --port 8000

worker:
	uv run --locked --no-sync python -m apps.workers.main

web:
	cd apps/web && npm run dev

test: test-backend

test-backend:
	uv run --locked --no-sync pytest

test-web:
	cd apps/web && npx playwright test

lint:
	uv run --locked --no-sync ruff check acli apps migrations tests
	uv run --locked --no-sync mypy acli apps migrations

typecheck:
	cd apps/web && npm run typecheck

web-build:
	cd apps/web && npm run build

security-check:
	uv run --locked --no-sync pip-audit
	cd apps/web && npm audit --audit-level=high

fmt:
	uv run --locked --no-sync ruff format acli apps migrations tests

clean:
	python -c "import pathlib, shutil; [shutil.rmtree(p, ignore_errors=True) for p in (pathlib.Path('__pycache__'), pathlib.Path('.pytest_cache'), pathlib.Path('.mypy_cache'), pathlib.Path('.ruff_cache'), pathlib.Path('.venv'), pathlib.Path('apps/web/node_modules'), pathlib.Path('apps/web/.next'))]"
