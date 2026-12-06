# ACLI Verification Record

## Phase 1 - Make it run (2026-12-06)

**Local Phase 1 exit validation: passed. Remote CI validation: pending.** Packaging, dependency locking, Python checks, frontend checks, readiness behavior, Docker configuration, and CI definitions have been implemented. The production frontend build and service-backed integration suite pass. The complete local Compose stack is running and healthy. The worker outbox dispatcher remains disabled until ACLI_WORKER_ORGANIZATION_ID is configured; there is no acli-demo organization in the current database. An ignored local Compose override selects PostgreSQL 15 because the existing named volume contains PostgreSQL 15 data; the tracked Compose definition remains PostgreSQL 16 for clean environments. Do not treat this as production readiness.

### Phase 1 verification results

| Area | Result | Evidence / limit |
|---|---|---|
| Python package and dependency lock | Passed | Unified `acli` package; `uv.lock` generated; `uv lock --check --offline` passed. |
| Python syntax and style | Passed | `compileall` passed; Ruff passed for `acli`, `apps`, `migrations`, and `tests`. |
| Python typing | Passed | Mypy reports no issues in 81 source files. |
| Python tests | Passed with services | `68 passed, 1 warning`; PostgreSQL RLS/ingestion, Redis, and Temporal integration tests ran against an isolated test database. The app worker was paused during this run to avoid sharing the same Temporal task queue with test workers. |
| Alembic migrations | Passed online | All 10 revisions applied to the isolated test DB; the application DB reports `0010_fix_approval_guard_json (head)`. Fixed async URL conversion and a duplicate-index revision discovered during live migration. |
| Frontend lint and types | Passed | ESLint and `tsc --noEmit` pass. |
| Frontend production build and serve | Passed | Next.js 16.5 production build compiles/prerenders all routes; `npm run start -- --hostname 127.0.0.1` serves `/` with HTTP 200 on port 3000. |
| Dependency audit | Passed | `npm audit --audit-level=high` found 0 vulnerabilities. |
| Readiness endpoint | Implemented and unit-covered | `/ready` probes the database and returns 503 when unavailable; `/health` remains liveness-only. |
| Compose configuration | Passed | `docker compose config --quiet` succeeds. |
| Live Compose stack | Passed locally | API healthy, PostgreSQL healthy, Redis healthy, Temporal running, and worker running. `/health` and `/ready` both return success. Existing PostgreSQL 15 volume is preserved via ignored `docker-compose.override.yml`; fresh PostgreSQL 16 startup against a new volume was not separately run. |
| CI | Added, not run remotely | Workflow covers Python, service-backed tests, migration, frontend build and dependency audits. |

### Phase 1 remaining exit work

1. Run the committed CI workflow on a remote runner and resolve any runner-only failures.
2. Before moving the existing local data to PostgreSQL 16, make a verified backup and perform a planned major-version upgrade; the current local override deliberately keeps PostgreSQL 15 so the existing volume remains usable.

The estimate recorded at the end of Phase 1 is historical; the current estimate is recorded below.

---

# Phase 2–6 implementation and verification (2026-12-06)

## Current verification results (updated 2026-12-06)

| Phase | Result | Evidence / remaining limit |
|---|---|---|
| 1 — Make it run | **Local exit checks pass** | Package dependencies and lockfile, Ruff, Mypy, frontend checks/build from earlier verification, readiness, migrations and CI definitions are present. Remote CI has not run. |
| 2 — Safe foundation | **Local exit checks pass** | OIDC/local-auth controls, tenant API and direct SQL isolation, restricted database role, and concurrent tenant-context tests are included in the passing service-backed suite. |
| 3 — Ingestion and outbox | **Local exit checks pass** | Website form integration verifies byte-identical raw request preservation, JSON preservation, atomic outbox, idempotent replays and tenant-key revocation. |
| 4 — Queue, worker and Temporal | **Process kill/restart acceptance passes locally** | A child worker is terminated while intelligence is blocked inside a specialist call. Temporal times out the lost attempt, a replacement worker resumes it, and assertions confirm one processing run and one work-item set. Duplicate delivery, retry and workflow lifecycle tests also pass. |
| 5 — Intelligence and decisions | **Offline contract/evaluation gate passes locally** | LangGraph stages, taxonomy, source-grounded evidence, UNKNOWN budget/timeline, prompt-injection review, tenant-configured score/priority/routing/SLA and mock-provider persistence pass. Promptfoo 0.127.0 runs four labelled cases locally (4/4 pass) and is configured as a CI gate. Live inference remains disabled by ADR-002; these fixtures do not measure real-model accuracy. |
| 6 — Work items and workflows | **Vertical-slice acceptance passes locally** | One PostgreSQL/API/Temporal test submits a website enquiry, verifies raw bytes, kills a worker during asynchronous analysis and recovers on a replacement worker, creates two routed/scored work items, verifies dashboard/detail evidence and assignment, then writes a note and closes an item with append-only status history. Replaying completed analysis returns the existing run/items. |

The current full backend suite reports **86 passed, 1 third-party deprecation warning**. Ruff and Mypy pass (91 Python source files). Promptfoo 0.127.0 passes all four offline labelled cases locally. Migration 0014 passed downgrade/upgrade and Alembic drift checks on the isolated test database. It was also applied to the existing local `acli` database; the organization count stayed at 16 before and after. `docker compose config --quiet` passes. The Docker engine returned access denied during this run, so the latest API/worker images could not be rebuilt or restarted. Remote CI has not yet run; CI provisions Temporal and the Promptfoo gate.

**Current production-target estimate: about 70%.** This is a planning estimate, not a measured metric. Phases 1-6 core acceptance paths pass locally. Production readiness still requires tenant-filtered retrieval/model-backed quality evaluation after provider approval, the complete analytics dashboard and domain workflows, rebuilt runtime images, remote CI evidence, production infrastructure and operational hardening. Continue from the remaining items in [project status](../implementation/project-status.md).

---
# Phase 0 Repository Verification

**Date:** 2026-12-06  
**Scope:** Historical baseline review before Phase 1 implementation. The findings below describe the checkout at that time; use the Phase 1 results above for current status.

## Inputs and gaps

- Read the supplied fix/build prompt and the project requirements prompt.
- Reviewed the PRD, platform architecture, LLD, AI/LLM specification, lead schema and flowchart text extracted under `docs/analysis/extracted/`, plus architecture/security/data-flow docs, ADRs, open decisions, traceability matrix, README and current project status.
- The original `docs/review/code-review.md` referenced by the build prompt is absent. Therefore its 39 numbered findings (B1-B12, S1-S9, D1-D8 and O1-O10) cannot be marked individually confirmed or disproved. Review findings below are independently verified against the current checkout.
- Source PPTX and diagram images are present, but the documentation audit says the PPTX was not extractable and images were not machine-read. Their visual details were not independently checked.

## Verified findings

| ID | Finding | Evidence / result | Status |
|---|---|---|---|
| V-01 | Python package metadata is incomplete | Root `pyproject.toml` declares `dependencies = []`, while API and worker dependencies are separately pinned in requirements files. A fresh `pip install -e .` does not install the application runtime. | Confirmed blocker |
| V-02 | Makefile hides check failures | `lint` and `fmt` append `|| true`; the lint target also omits mypy and pytest. | Confirmed blocker |
| V-03 | Python source contains syntax error | `python -m compileall -q apps packages tests` fails in `packages/decisionEngine/scoring.py:98` due to a literal `\n` at end of line. | Confirmed blocker |
| V-04 | Alembic import is shadowed from API working directory | `python -m alembic --version` succeeds from repository root (`alembic 1.20.1`) but from `apps/api` fails with `No module named alembic.__main__; 'alembic' is a package` because `apps/api/alembic/` shadows the installed library. The documented Makefile migration changes into that directory. | Confirmed blocker |
| V-05 | Pytest cannot collect tests in this environment | `python -m pytest -q` exits 1 before collecting tests with a pytest-asyncio internal error: `AttributeError: 'Package' object has no attribute 'obj'`. No test passed or failed at assertion level. | Confirmed blocker; environment/dependency compatibility also needs diagnosis |
| V-06 | CI is absent and documentation claims otherwise | No `.github/workflows` directory is present. README says CI is “to be added”; project prompt requires Ruff, mypy, pytest/PostgreSQL, TypeScript, frontend build and dependency/security checks. | Confirmed blocker |
| V-07 | Python quality tools are unavailable in current shell | `ruff` and `mypy` commands are not installed/available. Their checks were not run. | Not verified |
| V-08 | Frontend production build does not complete in current environment | `npm run build` reports successful compilation, then exits 1 at TypeScript stage with `spawn EPERM`. `npx tsc --noEmit` could not run because npm attempted to fetch `tsc` and network/cache access was unavailable. | Not verified; local process/network restriction may contribute |
| V-09 | Docker runtime could not be exercised | `docker compose config --quiet` succeeds. `docker ps` fails because Docker Desktop's Linux engine pipe is unavailable, so service startup, migration application and health/readiness checks were not run. | Not verified |
| V-10 | Readiness endpoint is missing | `apps/api/main.py` registers `/health` and `/`, but no `/ready` endpoint is implemented. README also only documents `/health`. | Confirmed gap |
| V-11 | Project status and traceability are stale/inconsistent | Project status reports M0-M3 complete and M6 in progress, but local verification cannot pass M0 exit checks. The traceability matrix still marks implemented areas such as tenant/RLS and ingestion “Not started” and references modules that do not exist at those paths. | Confirmed documentation defect |
| V-12 | Required code review input is missing | `docs/review/code-review.md` does not exist; only `docs/review/verification.md` is created by this review. | Confirmed input gap |
| V-13 | Current checkout contains substantial uncommitted work | `git status` reports numerous modified and untracked source, migration, test, UI and documentation files. These were preserved; this review made no application-code changes. | Confirmed repository state |

## Runtime checks performed

| Command | Result |
|---|---|
| `docker compose config --quiet` | Passed |
| `python -m alembic --version` from repository root | Passed: Alembic 1.20.1 |
| `python -m alembic --version` from `apps/api` | Failed due to local package shadowing |
| `python -m compileall -q apps packages tests` | Failed on V-03 |
| `python -m pytest -q` | Failed during collection on V-05; zero tests ran |
| `ruff check .` | Not run; Ruff unavailable |
| `mypy packages apps tests` | Not run; Mypy unavailable |
| `npm run build` | Failed after compile, at TypeScript stage (`spawn EPERM`) |
| `npx tsc --noEmit` | Not run; npm attempted uncached registry access |
| Docker service startup / database migrations | Not run; Docker engine unavailable |

## Phase and completion estimate

**Current delivery stage: Phase 0 (verification/plan), with Phase 1 (“Make it run”) as the immediate blocker.** The Phase 1 exit check is not met, so feature work beyond the existing foundation is not yet an end-to-end working product.

**Estimated completion toward the requested production-ready system: 25%.** This is a planning estimate, not a measured metric. The repository contains meaningful foundations for identity/RLS, website ingestion/outbox, queue/Temporal handoff, deterministic rules and work-item workflows. However, the code does not currently pass syntax/collection checks, its packaging and CI are incomplete, the dashboard and broader product areas are missing, live AI is intentionally deferred, integrations are not delivered, and production hardening/operational evidence is largely outstanding. At this time, no production exit criteria have been demonstrated.

Approximate phase status:

| Phase | Assessment |
|---|---|
| 0 Verify and plan | In progress; review document was missing, and runtime environment limits prevented full infrastructure checks |
| 1 Make it run | Blocked by confirmed Python syntax, Alembic shadowing, packaging, CI and test collection issues |
| 2 Safe foundation | Significant implementation exists; not verified by passing tenant-isolation tests or a production OIDC provider |
| 3 Ingestion and outbox | Significant implementation exists; acceptance tests could not run |
| 4 Queue, worker and Temporal | Significant implementation exists; recovery/duplicate delivery acceptance not verified |
| 5 Intelligence and decisions | Decision modules exist; live inference is explicitly deferred, and AI evaluation/injection gates are not present in CI |
| 6 Work items and workflows | Partial implementation; full enquiry-to-resolution exit test is not verified |
| 7 Dashboard | Not started as the specified analytics dashboard |
| 8 Integrations | Not started beyond website forms |
| 9 Production hardening | Not started / no measured production targets or deployment evidence |

## Recommended next steps

1. Complete Phase 1: fix syntax/import shadowing, establish one installable package/dependency source, make checks fail correctly, add CI, then run tests and the local stack in an environment with Docker available.
2. Complete Phase 2 tenant/auth verification, including API and direct-SQL isolation and concurrent tenant-context tests.
3. Re-run Phase 3-6 acceptance checks and close gaps in policies, idempotency/recovery and lifecycle workflows.
4. Build the dashboard and validate its API-backed metrics and primary journeys.
5. Add provider integrations one at a time after selecting them and preparing sandbox access.
6. Define production targets and finish security, recovery, observability, performance, deployment and rollback evidence before making any production-readiness claim.

Phase 0 and Phase 1 findings above describe historical checkout states. Use the current Phase 2–6 verification table above for delivery status.
