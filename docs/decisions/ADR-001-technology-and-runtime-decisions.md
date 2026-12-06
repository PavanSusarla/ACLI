# ADR-001 — Technology and runtime decisions

**Status:** Proposed (adopted provisionally for Milestone 0)  
**Date:** 2026-12-03  
**Author:** Engineering (autonomous delivery team)  
**Supersedes:** None

## 1. Context

ACLI is a multi-tenant B2B SaaS platform. The authoritative documents (PRD, Architecture, LLD, AI LLM Design Specification, Lead Data Schema) specify a technology baseline but leave several runtime and provider choices open (Architecture R16, AI Spec open decisions). This ADR records the baseline technology and runtime decisions needed to begin implementation, distinguishing **binding baseline** decisions from **open business decisions** that must not be defaulted.

## 2. Binding technology baseline

| Concern | Decision | Rationale |
|---------|----------|-----------|
| Backend language/framework | Python 3.11+, FastAPI | Authoritative baseline |
| Backend data | SQLAlchemy 2.x, Alembic, async database access | Authoritative baseline |
| Database | PostgreSQL with pgvector | Source of truth + tenant-filtered semantic retrieval |
| Cache / coordination | Redis | Caching and transient coordination |
| Queue (production) | AWS SQS | Authoritative baseline; at-least-once delivery |
| Queue (local dev) | Local in-memory / file-backed adapter behind the same interface | Local dev without AWS credentials; preserves real interfaces |
| Object storage (production) | AWS S3 | Authoritative baseline |
| Object storage (local dev) | Local filesystem adapter behind the same interface | Local dev without AWS credentials |
| Workflow orchestration | Temporal (self-hosted via Docker Compose locally) | Durable workflows, timers, approvals, retries |
| AI orchestration | LangGraph + LangChain | Authoritative baseline |
| LLM access | Provider-independent LangChain adapter | No provider locked in; see §4 |
| Local LLM | `stub` provider (deterministic local stand-in) | Labeled non-production; enables Milestone 0–4 without credentials |
| AI observability | Langfuse | Authoritative baseline; disabled by default locally |
| Frontend | Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui | Authoritative baseline |
| Frontend state | TanStack Query, React Hook Form, Zod | Authoritative baseline |
| Charts | Recharts | Authoritative baseline |
| Icons | Lucide | Authoritative baseline |
| API testing | Pytest, HTTPX | Authoritative baseline |

## 2.2 Runtime decisions

| Decision | Value | Notes |
|----------|-------|-------|
| Orchestration ordering (Arch R1) | Worker starts Temporal; Temporal runs LangGraph as an activity; then one lifecycle workflow per work item | Gives one retry/recovery point; releases SQS quickly |
| Retrieval order (Arch R2) | Context retrieval before specialist analysis | Specialists need retrieved evidence |
| Unknown scoring (Arch R7, Option A) | Unknown factors receive a documented neutral default; shown as unknown, not negative | Preserves "unknown is not negative" principle |
| Graph parallel writes (Arch R4) | Specialists write to separate state keys; shared lists use reducers | Prevents branch overwrite |
| Idempotency key scope (Arch R5) | Inbound: (tenant, account, external message ID); Work items: (tenant, communication, intent instance, operation) | Prevents duplicate work on retry |
| Per-conversation serialization (Arch R6) | Serialize decision step per conversation/customer; re-check open items inside lock | SQS does not guarantee ordering |
| Lead number format | Readable IDs (LEAD-1001) unique per organization, alongside UUID PKs | LLD proposal T-09 |
| Prompt storage | Repository files under `packages/intelligence/prompts/` with semantic version + changelog | Labeled proposed; no tenant-editable config in v1 |
| Temporal deployment | Self-hosted (local Docker Compose); Temporal Cloud option for production | R16 |
| Vector retrieval | Tenant-filtered pgvector; `organization_id` on every query; iterative index scans (pgvector 0.8.0+) | R11 |

### 2.3 Authentication (local development)

A **safe local development authentication configuration** is provided. It is explicitly **not** production OIDC:

## 3. Open business decisions (not defaulted here)

The following cannot be safely defaulted without changing business semantics or committing to compliance obligations. They are recorded in `docs/analysis/open-decisions.md` (BD-01…BD-07) and will be closed by the product/security owners before production:

- BD-01 Lead qualification threshold (no default; `UNSCORED` until tenant configures)
- BD-02 LLM provider and models (no default; `stub` locally)
- BD-03 Identity provider / OIDC issuer (local dev adapter only)
- BD-04 CRM integration target (interface defined; no CRM adapter in v1 MVP)
- BD-05 Numeric SLA / latency / availability / recovery targets
- BD-06 Embedding model / chunking / retrieval parameters
- BD-07 Confidence thresholds per intent and tenant

## 4. LLM provider decision (deferred)

No LLM provider is selected in this ADR. Selection requires:
- Data-use agreement review (no automatic training on customer data — PRD non-goal).
- Privacy / residency confirmation.
- Cost and latency budgeting.

Until a provider is selected and credentials are configured, `LLM_PROVIDER=stub` returns deterministic, schema-valid extraction results so the full vertical slice can be built and tested locally. The stub is labeled as a development stand-in and does not represent real model behavior.

## 5. Consequences

- Positive: implementation can begin immediately without external credentials; modular adapters keep provider/SQS/S3/OIDC swappable.
- Negative: production deployment requires credential configuration, provider selection, OIDC issuer setup, and numeric target definition (Milestone 10).
- The `stub` LLM must never be presented as a production AI capability.

## 6. Review

Revisit at Milestone 10 (production engineering) and whenever BD-01…BD-07 are closed. Any change to this ADR requires a new ADR version; this document is immutable once superseded.

- `AUTH_PROVIDER=local` enables a built-in dev adapter.
- It issues short-lived bearer tokens for known local users within a single demo organization.
- It does not implement real OAuth flows, ID token verification, or certificate-based trust.
- The production OIDC path (`AUTH_PROVIDER=oidc`) uses the same adapter interface so swapping in a real provider requires no application rewrite.

| E2E testing | Playwright | Authoritative baseline |
| AI evaluation | Promptfoo, labelled datasets, Ragas where applicable | Authoritative baseline |
| Containerization | Docker + Docker Compose (local), ECS Fargate (production) | Authoritative baseline |
| Infrastructure as code | Terraform (production foundation) | Authoritative baseline |
| CI | GitHub Actions foundation | Authoritative baseline |
