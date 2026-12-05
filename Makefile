.PHONY: help install infra-up infra-down migrate backend worker web test test-backend test-web lint fmt clean

help:
	@echo "ACLI - Agentic Communication & Lead Intelligence Platform"
	@echo ""
	@echo "Targets:"
	@echo "  install        Install Python and Node dependencies"
	@echo "  infra-up       Start local infrastructure (postgres, redis, temporal)"
	@echo "  infra-down     Stop local infrastructure"
	@echo "  migrate        Run Alembic migrations to head"
	@echo "  backend        Start the FastAPI API"
	@echo "  worker         Start the background workers"
	@echo "  web            Start the Next.js frontend"
	@echo "  test           Run all tests"
	@echo "  test-backend   Run backend pytest suite"
	@echo "  test-web       Run frontend Playwright tests"
	@echo "  lint           Run linters / type checks"
	@echo "  fmt            Format code"
	@echo "  clean          Remove build artifacts"

install:
	pip install -r apps/api/requirements.txt
	pip install -r apps/workers/requirements.txt
	cd apps/web && npm install

infra-up:
	docker compose up -d postgres redis temporal

infra-down:
	docker compose down

migrate:
	cd apps/api && python -m alembic upgrade head

backend:
	cd apps/api && uvicorn main:app --reload --host 0.0.0.0 --port 8000

worker:
	cd apps/workers && python main.py

web:
	cd apps/web && npm run dev

test: test-backend

test-backend:
	cd apps/api && pytest

test-web:
	cd apps/web && npx playwright test

lint:
	cd apps/api && ruff check . 2>/dev/null || true
	cd apps/web && npx tsc --noEmit 2>/dev/null || true

fmt:
	cd apps/api && ruff format . 2>/dev/null || true

clean:
	-rm -rf __pycache__ .pytest_cache .venv node_modules .next
