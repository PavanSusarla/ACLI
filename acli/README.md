# ACLI — Agentic Communication & Lead Intelligence Platform

Multi-tenant B2B SaaS that transforms incoming business communications into multiple independently managed, evidence-backed, auditable work items.

## Core principle

**AI recommends. Deterministic business rules decide. Temporal executes. Humans control sensitive actions.**

## Technology stack

- Frontend: Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query, React Hook Form, Zod, Recharts, Lucide
- Backend: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, asyncpg
- Intelligence target: LangGraph, LangChain, Pydantic structured outputs, pgvector, Langfuse (the extraction graph and live inference are not wired yet)
- Workflow: Temporal lifecycle and approval coordination; SLA timers and escalation reconciliation remain incomplete
- Infrastructure: PostgreSQL, Redis Streams, object storage, container runtime, and secrets manager
- Testing: Pytest, HTTPX, Playwright, Promptfoo

## Repository structure

```
acli/
├── apps/           # runtime entry points (api, workers, web)
├── acli/           # installable Python namespace (core, db, workflows, decisions, ...)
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
- uv (installs the exact Python dependency graph from `uv.lock`)
- Node.js 18+ and npm
- Docker & Docker Compose (for local infrastructure)
- (Optional) Temporal CLI, AWS CLI

## Environment configuration

Copy `.env.example` to `.env` and fill in values. Never commit real credentials.

```powershell
Copy-Item .env.example .env
```

Install the Python project and its pinned development tools from the repository
root, then install the web dependencies from the committed npm lock file:

```powershell
uv sync --locked --extra dev
cd apps/web
npm ci
cd ../..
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

3. Run migrations from the repository root (Alembic uses `DATABASE_SYNC_URL`):

```powershell
make migrate
```

## Starting local infrastructure

```powershell
docker compose up -d
```

## Starting the backend (API)

```powershell
make backend
```

Liveness endpoint: `http://localhost:8000/health`
Readiness endpoint (checks PostgreSQL): `http://localhost:8000/ready`

Public website form submissions use `POST /api/v1/communications`. When
`BOT_PROTECTION_ENABLED=true`, the client must send its one-use Turnstile
response in the `X-Turnstile-Token` header. The server verifies it with
Cloudflare and checks the configured hostname and action before persisting the
form. Production configuration requires bot protection, its secret, and exact
allowed hostnames.

Local API development uses a deliberately limited identity adapter. With
`APP_ENV=local` and `AUTH_PROVIDER=local`, request a short-lived token from
`POST /api/v1/auth/local/session`. The configured subject must already have an
active membership for the selected organization; select that organization with
`X-Organization-ID`. The endpoint does not accept a user or tenant in the
request and is disabled outside local mode. This is not production sign-in.

## Starting the workers

The outbox dispatcher is tenant-scoped. Configure the tenant UUID through the
trusted worker environment; do not derive it from an HTTP request. The worker
publishes to the `acli:events` Redis Stream and runs the consumer group that
validates messages against tenant-scoped outbox rows. Delivery is at least
once, so downstream consumers must deduplicate by `event_id`.

```powershell
$env:ACLI_WORKER_ORGANIZATION_ID = "<organization-uuid>"
make worker
```

The worker process can start without a tenant UUID, but the outbox dispatcher
stays disabled until `ACLI_WORKER_ORGANIZATION_ID` is configured. Set it to an
existing organization before expecting newly accepted messages to be published.

## Inspecting and replaying dead-letter events

List recent dead-letter metadata without printing message payloads:

```powershell
python apps/workers/dead_letters.py list --count 100
```

Replay one event only after reviewing its ID and failure reason:

```powershell
python apps/workers/dead_letters.py replay "<dead-letter-stream-id>" --confirm
```

Replay validates the event envelope and event type, then atomically moves it
back to the main stream. The worker still checks the tenant-scoped outbox row
before starting Temporal. ACLI does not automatically trim the dead-letter
stream; set its retention only after the applicable customer-data retention
policy is defined. Production Redis must be private, TLS-enabled, and configured
with cluster mode disabled for the cross-stream replay transaction.

## Starting the frontend

```powershell
make web
```

Frontend: `http://localhost:3000`

## Running tests

### Backend (Pytest)

```powershell
make test
make lint
make typecheck
make web-build
```

### Frontend (Playwright)

```powershell
cd apps/web
npm install --save-dev @playwright/test
npx playwright install
npx playwright test
```

## CI pipeline

The `.github/workflows/ci.yml` pipeline runs Ruff, Mypy, Pytest with PostgreSQL
and Redis, frontend lint/type checks/build, and Python/Node dependency audits.

## Demo credentials

No demo account or tenant is seeded automatically, and no real credentials are
stored in this repository. Provision a local identity and organization
membership before using the local session endpoint (see
`docs/decisions/ADR-001-technology-and-runtime-decisions.md`).

## Production deployment

The current checkout is a locally runnable implementation, not a production-ready release. Phases 4–6 still have incomplete acceptance checks; the full analytics dashboard, integrations, deployment automation, backup/restore drills and operational targets remain. See `docs/implementation/project-status.md` and `docs/review/verification.md` for current verification and limits.

Production infrastructure is not provisioned by this repository's local Compose
setup. Use a private Redis deployment with TLS for Redis Streams in production,
and provision the database, object storage, secrets, and network policies through
reviewed infrastructure as code before deployment. Do not declare production
readiness until security review, tenant-isolation tests, and load testing pass.
