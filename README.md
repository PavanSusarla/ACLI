# ACLI — Agentic Communication & Lead Intelligence Platform

Multi-tenant B2B SaaS that transforms incoming business communications into multiple independently managed, evidence-backed, auditable work items.

## Core principle

**AI recommends. Deterministic business rules decide. Temporal executes. Humans control sensitive actions.**

## Technology stack

- Frontend: Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query, React Hook Form, Zod, Recharts, Lucide
- Backend: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, asyncpg
- Intelligence: LangGraph, LangChain, Pydantic structured outputs, pgvector, Langfuse
- Workflow: Temporal (durable workflows, idempotent activities, SLA timers, human approvals)
- Infrastructure: PostgreSQL, Redis, AWS SQS/S3 (with local dev adapters), AWS ECS Fargate, Secrets Manager
- Testing: Pytest, HTTPX, Playwright, Promptfoo

## Repository structure

```
acli/
├── apps/           # runtime entry points (api, workers, web)
├── packages/       # domain modules (core, db, identity, tenancy, ingestion, intelligence, decisions, ...)
├── evals/          # AI eval datasets, promptfoo
├── infra/          # docker, aws, terraform
├── docs/           # source, analysis, architecture, decisions, implementation, testing
├── tests/          # shared & integration tests
├── docker-compose.yml
├── .env.example
├── Makefile
└── pyproject.toml
```

## Prerequisites

- Python 3.11+ (3.13 tested)
- Node.js 18+ and npm
- Docker & Docker Compose (for local infrastructure)
- (Optional) Temporal CLI, AWS CLI

## Environment configuration

Copy `.env.example` to `.env` and fill in values. Never commit real credentials.

```powershell
cp .env.example .env
```

## Database setup

1. Start local infrastructure:

```powershell
docker compose up -d postgres redis temporal
```

2. Create the database (the `acli` database and `acli` user are created by docker-compose):

```powershell
# Backend must be able to reach postgres at localhost:5432
```

3. Run migrations:

```powershell
cd apps/api
python -m alembic upgrade head
```

## Starting local infrastructure

```powershell
docker compose up -d
```

## Starting the backend (API)

```powershell
cd apps/api
pip install -r requirements.txt
python -m alembic upgrade head
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Health endpoint: `http://localhost:8000/health`

## Starting the workers

```powershell
cd apps/workers
pip install -r requirements.txt
python main.py
```

## Starting the frontend

```powershell
cd apps/web
npm install
npm run dev
```

Frontend: `http://localhost:3000`

## Running tests

### Backend (Pytest)

```powershell
cd apps/api
pip install pytest pytest-asyncio httpx
pytest
```

### Frontend (Playwright)

```powershell
cd apps/web
npm install --save-dev @playwright/test
npx playwright install
npx playwright test
```

## CI pipeline

See `Makefile` and `.github/workflows` (to be added). The foundation runs lint, type checks, and tests.

## Demo credentials

No real credentials are stored in this repository. Local development authentication uses a safe, explicitly non-production adapter (see `docs/decisions/ADR-001-technology-and-runtime-decisions.md`).

## Production deployment

Production AWS infrastructure (ECS Fargate, RDS PostgreSQL, ElastiCache Redis, SQS, S3, Secrets Manager) is defined under `infra/`. Do not declare production readiness until security review, tenant-isolation tests, and load testing pass.
