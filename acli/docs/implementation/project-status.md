# ACLI Project Status

> **Current verification (2026-12-06):** Phases 1-3 pass local exit checks. Phase 4's process-kill/restart test now terminates a worker during an in-flight provider call and verifies Temporal recovery with one processing run and one work-item set. Phase 5's typed LangGraph pipeline and four labelled Promptfoo cases pass locally and run as a CI gate. Phase 6's website-enquiry-to-closure path passes locally through Temporal, including exact payload retention, assignment, dashboard visibility and audit history. Estimated completion of the complete production product: **about 70%**. Production deployment and later product milestones remain; see the verification record for current limits.

**Last updated:** 2026-12-06
**Repository:** `C:\AAA Projects\ACLI\acli`
**Current milestone:** M6 - durable work-item lifecycle and approvals

## Milestones

| Milestone | Scope | Status |
|-----------|-------|--------|
| M0 | Repository, local runtime, PostgreSQL, Redis, Temporal, configuration, logging, migrations, test foundation | Complete |
| M1 | Identity, organizations, RBAC, tenant-aware sessions, database row-level security | Complete; production identity provider remains an external choice |
| M2 | Website form ingestion, validation, rate limiting, original payload retention, normalization, idempotency, transactional outbox | Complete |
| M3 | Outbox publisher, Redis Streams consumer groups, idempotent Temporal handoff, retries and dead-letter handling | Complete; retention policy remains open |
| M4 | Structured AI extraction, intent detection, tenant-filtered retrieval, confidence and recommendations | Provider-neutral LangGraph extraction and evidence grounding are implemented; tenant-filtered retrieval remains open; live inference remains deferred by ADR-002 |
| M5 | Deterministic scoring, qualification, priority, SLA, routing, duplicate checks and work-item generation | Tenant-configured scoring, priority, routing, SLA and idempotent multi-intent proposals pass; labelled offline Promptfoo gate passes locally and is in CI; SLA calendar policy remains |
| M6 | Work-item persistence, lifecycle workflows, approvals, escalation, recovery and closure | Website enquiry to Temporal processing, in-flight worker kill/restart, assigned work items, dashboard, notes, status audit and closure pass local acceptance |
| M7 | Responsive operational dashboard, inbox, work-item details and employee actions | Partial operational UI/API; full analytics dashboard remains |
| M8 | Lead, support, bug and upgrade workflows; multi-intent handling and approval centre | Not started |
| M9 | Gmail integration, OAuth, sync, attachment handling and integration health | Not started; requires Google Workspace credentials and tenant consent |
| M10 | Production security/reliability review, tenant tests, e2e/evals, observability, performance, backups, container builds and cloud infrastructure | Not started |

## Current implementation

- M0-M3 are implemented and Redis Streams is the only queue. SQS is not used.
- Website form acceptance is tenant-key authenticated, validated, size-limited, bot-check capable, idempotent, and stored with its outbox event in one transaction.
- The parsed request is stored as JSONB and the exact inbound request bytes are separately stored as `raw_payload_bytes`, preserving source formatting and encoding for audits.
- The Redis consumer verifies queue messages against tenant-scoped outbox rows, starts deterministic Temporal workflows, retries transient failures, dead-letters after a configured delivery limit, and supports confirmed operator replay.
- M4 validates structured communication intelligence, tenant-configured taxonomy, and source-bound evidence. Processing runs persist schema/provider/version, validated results, review reasons, usage, cost, and latency fields under PostgreSQL RLS.
- The LangGraph pipeline runs understanding and intent detection, fans out specialist extraction per intent, validates tenant taxonomy, checks every evidence quote against the source, and flags prompt-injection patterns for review. Provider calls are injected; fixture tests do not enable production inference.
- Per ADR-002, inference defaults off. Production rejects mock or live inference. Amazon Bedrock in `ap-southeast-2` and Nova Micro are future candidates only; no model calls or inference charges are active.
- M5 includes deterministic configured scoring with explicit unknown baselines, qualification with no default threshold, explicit priority/routing rules, wall-clock SLA calculations, and multi-intent proposals with tenant-scoped retry keys.
- M6 has tenant-scoped work items, communications, status history, assignments, SLA records, workflow execution records, and approvals. Composite foreign keys and forced RLS cover the tenant-owned tables.
- Authenticated work-item routes support creation from an existing communication, listing/detail, version-checked status changes, and auditable assignment. Approval requests are typed and bound to action versions; the requester cannot approve their own request. Approval only records a human decision and does not execute an external action.
- Employee work-item notes are tenant-scoped, idempotent, immutable, and shown in the detail response. Status history remains append-only and immutable.
- Work-item create/status outbox events start and signal a deterministic Temporal lifecycle workflow. An end-to-end local PostgreSQL/Redis/Temporal test verifies close and workflow execution persistence.
- API and worker images build as non-root containers; runtime/test dependencies are separated.

## Remaining work and known blockers

1. Finish tenant-filtered retrieval and model-backed quality evaluation only after the inference provider/data-use decision is approved; fixture evaluations do not measure real-model accuracy.
2. Finish dashboard analytics and domain-specific lead/support/bug/upgrade workflows. Current dashboard and work-item pages cover core operations but not the full requested analytics and workflow set.
3. The local outbox dispatcher needs `ACLI_WORKER_ORGANIZATION_ID` for the selected tenant before website enquiries are published by the running worker.
4. The Docker engine was unavailable during this verification, so the latest API/worker source changes have not been rebuilt into running images. Remote CI has not yet run.
5. M9 Gmail requires a Google Cloud OAuth app, approved redirect URI/domain, tenant consent, and secret storage.
6. M10 still needs production account/identity choices, private managed services, secrets, backups and restore drills, monitoring, deployment/rollback automation, vulnerability scanning, performance targets, and an operational runbook.
7. Resolve dead-letter retention, qualification and confidence thresholds, retention/deletion rules, SLA calendar/pause behavior, escalation targets, and RPO/RTO with the pilot tenant/security owner.

## Open decisions

See `docs/analysis/open-decisions.md` and ADR-002. Important external choices include BD-01 qualification threshold, BD-02 deferred inference provider/model/data use, BD-03 OIDC issuer, BD-05 service/recovery targets, BD-06 embedding/retrieval settings, and BD-07 confidence thresholds.
