# Requirements Traceability Matrix — ACLI

Links each confirmed requirement (C-01…C-30) to its source, implementation location, and tests. This is a living document; update it as code is written.

| Req | Description | Source | Implementation (files/tests) | Status | Verified by |
|-----|-------------|--------|------------------------------|--------|-------------|
| C-01 | Multi-tenant isolation, RBAC, PostgreSQL RLS | PRD, Arch §19, LLD | `acli/core/tenancy.py`, `acli/db/`, `apps/api/dependencies/auth.py` | Verified locally | `tests/test_tenant_rls.py`, `tests/test_workspace_api.py` |
| C-02 | Four v1 workflows (lead, support, bug, upgrade) | PRD §2.4, Arch §2.2 | `acli/decisions/`, `acli/workflows/`, `acli/intelligence/` | Not started | Workflow tests |
| C-03 | 13-intent taxonomy, tenant-configurable | Arch Table 16, AI Spec §13 | `acli/intelligence/taxonomy.py`, config tables | Not started | Taxonomy unit tests |
| C-04 | Multiple linked work items per communication | PRD WI-1, Arch §9.2 | `acli/work_management/`, `acli/decisions/` | Not started | Multi-intent scenario test |
| C-05 | AI recommends / rules decide / Temporal executes / humans control | PRD principle, Arch §3.3 | `acli/intelligence/`, `acli/decisions/`, `acli/workflows/` | Not started | Separation-of-concerns review |
| C-06 | No LLM in webhook; acknowledge after persistence | PRD ING-4, Arch §4 | `apps/api/routers/communications.py` | Verified locally | `tests/test_website_ingestion.py` |
| C-07 | Original communication preserved unchanged | PRD ING-2, LLD | `apps/api/routers/communications.py`, `acli/db/models/communications.py` | Verified locally | `tests/test_website_ingestion.py` |
| C-08 | Transactional outbox (comm + event in one txn) | PRD, Arch §6 | `acli/outbox/service.py`, `apps/api/routers/communications.py` | Verified locally | `tests/test_website_ingestion.py` |
| C-09 | Idempotent consumers; at-least-once queue | Arch §6.5, §18 | `acli/outbox/consumer.py`, `acli/event_queue/` | Verified locally | `tests/test_redis_consumer.py`, `tests/test_outbox_dispatcher.py` |
| C-10 | Lead scoring is rules-engine out of 100; LLM extracts facts only | Lead Schema §33, Arch §9.4 | `acli/decision_engine/scoring.py` | Rules verified; extraction not wired | `tests/test_decision_engine.py` |
| C-11 | Unknown not negative evidence | Lead Schema §35, AI Spec §7 | `acli/decision_engine/scoring.py`, `acli/intelligence/schemas.py` | Verified locally | `tests/test_decision_engine.py` |
| C-12 | Qualification threshold tenant-configurable; UNSCORED default | Lead Schema §40, AI Spec §89 | `acli/decision_engine/qualification.py` | Verified locally | `tests/test_decision_engine.py` |
| C-13 | Qualification enum UNSCORED/UNQUALIFIED/QUALIFIED | Lead Schema table | `acli/db/models/leads.py` | Not started | Model constraint tests |
| C-14 | Lead stages NEW…DISQUALIFIED | Lead Schema table | `acli/db/models/leads.py`, `acli/workflows/` | Not started | Lifecycle transition tests |
| C-15 | Work-item types (LEAD, TICKET, BUG, UPGRADE, …) | Arch §9.2, LLD | `acli/db/models/work_items.py`, `acli/work_management/` | Not started | Work-item type tests |
| C-16 | Specialist nodes per intent, parallel, separate outputs | Arch §8.6, AI Spec §14 | `acli/intelligence/nodes/` | Not started | Specialist execution tests |
| C-17 | Evidence per extracted value | Lead Schema §10, AI Spec §164 | `acli/intelligence/validation.py`, `acli/db/models/extracted_entities.py` | Not started | Evidence grounding tests |
| C-18 | Human review triggers | AI Spec §90 | `acli/approvals/review.py`, `acli/intelligence/` | Not started | Review routing tests |
| C-19 | Approval for proposals/discounts/scope changes/critical complaint close | PRD APR-1, Arch Table 26 | `apps/api/routers/approvals.py` | Implemented; API verified | `tests/test_workspace_api.py` |
| C-20 | Approval bound to one action version | PRD APR-2, Arch principle | `apps/api/routers/approvals.py`, `acli/db/models/approvals.py` | Verified locally | `tests/test_workspace_api.py`, `tests/test_work_items_rls.py` |
| C-21 | Temporal durable workflows; no DB/network in workflow defs | Arch §12, LLD | `acli/workflows/`, `acli/outbox/consumer.py` | Implemented; full crash recovery not verified | `tests/test_temporal_workflow.py`, `tests/test_work_item_outbox_temporal_e2e.py` |
| C-22 | Idempotent activities | Arch §18.1, LLD | `acli/workflows/activities/` | Not started | Activity idempotency tests |
| C-23 | UUID PKs, UTC timestamps, organization_id on tenant tables | LLD conventions | `acli/db/models/` | Not started | Schema migration tests |
| C-24 | Non-owner DB role, FORCE RLS, tenant context per txn | Arch R10 | `acli/db/session.py`, `migrations/`, `infra/docker/` | Verified locally | `tests/test_tenant_rls.py`, `tests/test_processing_runs_rls.py` |
| C-25 | Prompt-injection protection | Arch §19.1, AI Spec §114 | `acli/intelligence/guardrails.py`, prompts | Not started | Injection adversarial tests |
| C-26 | Tenant-filtered pgvector retrieval | Arch §8.5, AI Spec §104 | `acli/intelligence/retrieval.py`, pgvector index | Not started | Cross-tenant retrieval tests |
| C-27 | Audit trail (model/prompt/schema versions, intents, decisions, approvals) | PRD AUD-1, Arch §15.7 | `acli/audit/`, `acli/db/models/audit_logs.py` | Not started | Audit completeness tests |
| C-28 | No automatic training on customer data | PRD non-goal, Arch §15.4 | `acli/intelligence/`, documentation | Not started | Config/behavior review |
| C-29 | Website form ingestion endpoint | PRD ING-1, Milestone 2 | `apps/api/routers/communications.py` | Verified locally | `tests/test_website_ingestion.py` |
| C-30 | First critical acceptance test (end-to-end vertical slice) | PRD §11 | API, intelligence, decisions, work items and workflows | Incomplete | Full enquiry-to-closure test still required |
