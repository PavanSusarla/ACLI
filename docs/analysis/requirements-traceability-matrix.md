# Requirements Traceability Matrix — ACLI

Links each confirmed requirement (C-01…C-30) to its source, implementation location, and tests. This is a living document; update it as code is written.

| Req | Description | Source | Implementation (files/tests) | Status | Verified by |
|-----|-------------|--------|------------------------------|--------|-------------|
| C-01 | Multi-tenant isolation, RBAC, PostgreSQL RLS | PRD, Arch §19, LLD | `packages/tenancy/`, `packages/db/`, `apps/api/middleware/` | Not started | Cross-tenant negative tests |
| C-02 | Four v1 workflows (lead, support, bug, upgrade) | PRD §2.4, Arch §2.2 | `packages/decisions/`, `packages/workflows/`, `packages/intelligence/` | Not started | Workflow tests |
| C-03 | 13-intent taxonomy, tenant-configurable | Arch Table 16, AI Spec §13 | `packages/intelligence/taxonomy.py`, config tables | Not started | Taxonomy unit tests |
| C-04 | Multiple linked work items per communication | PRD WI-1, Arch §9.2 | `packages/work_management/`, `packages/decisions/` | Not started | Multi-intent scenario test |
| C-05 | AI recommends / rules decide / Temporal executes / humans control | PRD principle, Arch §3.3 | `packages/intelligence/`, `packages/decisions/`, `packages/workflows/` | Not started | Separation-of-concerns review |
| C-06 | No LLM in webhook; acknowledge after persistence | PRD ING-4, Arch §4 | `packages/ingestion/webhooks/`, `apps/api/routers/` | Not started | Ingestion tests |
| C-07 | Original communication preserved unchanged | PRD ING-2, LLD | `packages/ingestion/`, `packages/db/models/` | Not started | Original-vs-stored comparison |
| C-08 | Transactional outbox (comm + event in one txn) | PRD, Arch §6 | `packages/core/outbox.py`, `packages/db/session.py` | Not started | Outbox atomicity test |
| C-09 | Idempotent consumers; at-least-once queue | Arch §6.5, §18 | `packages/core/idempotency.py`, `apps/workers/queue/` | Not started | Duplicate delivery test |
| C-10 | Lead scoring is rules-engine out of 100; LLM extracts facts only | Lead Schema §33, Arch §9.4 | `packages/decisions/scoring.py` | Not started | Scoring rule unit tests |
| C-11 | Unknown not negative evidence | Lead Schema §35, AI Spec §7 | `packages/decisions/scoring.py`, `packages/intelligence/` | Not started | UNKNOWN handling tests |
| C-12 | Qualification threshold tenant-configurable; UNSCORED default | Lead Schema §40, AI Spec §89 | `packages/decisions/qualification.py`, config tables | Not started | Qualification tests |
| C-13 | Qualification enum UNSCORED/UNQUALIFIED/QUALIFIED | Lead Schema table | `packages/db/models/leads.py` | Not started | Model constraint tests |
| C-14 | Lead stages NEW…DISQUALIFIED | Lead Schema table | `packages/db/models/leads.py`, `packages/workflows/` | Not started | Lifecycle transition tests |
| C-15 | Work-item types (LEAD, TICKET, BUG, UPGRADE, …) | Arch §9.2, LLD | `packages/db/models/work_items.py`, `packages/work_management/` | Not started | Work-item type tests |
| C-16 | Specialist nodes per intent, parallel, separate outputs | Arch §8.6, AI Spec §14 | `packages/intelligence/nodes/` | Not started | Specialist execution tests |
| C-17 | Evidence per extracted value | Lead Schema §10, AI Spec §164 | `packages/intelligence/validation.py`, `packages/db/models/extracted_entities.py` | Not started | Evidence grounding tests |
| C-18 | Human review triggers | AI Spec §90 | `packages/approvals/review.py`, `packages/intelligence/` | Not started | Review routing tests |
| C-19 | Approval for proposals/discounts/scope changes/critical complaint close | PRD APR-1, Arch Table 26 | `packages/approvals/`, `apps/api/routers/approvals.py` | Not started | Approval flow tests |
| C-20 | Approval bound to one action version | PRD APR-2, Arch principle | `packages/approvals/`, `packages/db/models/approvals.py` | Not approved yet | Approval version tests |
| C-21 | Temporal durable workflows; no DB/network in workflow defs | Arch §12, LLD | `packages/workflows/`, `apps/workers/temporal/` | Not started | Temporal workflow tests |
| C-22 | Idempotent activities | Arch §18.1, LLD | `packages/workflows/activities/` | Not started | Activity idempotency tests |
| C-23 | UUID PKs, UTC timestamps, organization_id on tenant tables | LLD conventions | `packages/db/models/` | Not started | Schema migration tests |
| C-24 | Non-owner DB role, FORCE RLS, tenant context per txn | Arch R10 | `packages/db/session.py`, `infra/docker/` | Not started | RLS bypass tests |
| C-25 | Prompt-injection protection | Arch §19.1, AI Spec §114 | `packages/intelligence/guardrails.py`, prompts | Not started | Injection adversarial tests |
| C-26 | Tenant-filtered pgvector retrieval | Arch §8.5, AI Spec §104 | `packages/intelligence/retrieval.py`, pgvector index | Not started | Cross-tenant retrieval tests |
| C-27 | Audit trail (model/prompt/schema versions, intents, decisions, approvals) | PRD AUD-1, Arch §15.7 | `packages/audit/`, `packages/db/models/audit_logs.py` | Not started | Audit completeness tests |
| C-28 | No automatic training on customer data | PRD non-goal, Arch §15.4 | `packages/intelligence/`, documentation | Not started | Config/behavior review |
| C-29 | Website form ingestion endpoint | PRD ING-1, Milestone 2 | `apps/api/routers/ingestion.py`, `packages/ingestion/` | Not started | Ingestion endpoint tests |
| C-30 | First critical acceptance test (end-to-end vertical slice) | PRD §11 | All of the above | Not started | Full vertical-slice e2e test |
