# System Architecture — ACLI

## 1. Overview

ACLI is a modular monolith B2B SaaS platform that transforms incoming business communications into multiple independently managed, evidence-backed, auditable work items.

**Core architectural principle (preserved throughout):** AI recommends. Deterministic business rules decide. Temporal executes. Humans control sensitive actions.

## 2. Runtime components

| Component | Responsibility | Must not do |
|-----------|---------------|-------------|
| Next.js (App Router) | User interface | Execute business decisions |
| FastAPI | APIs, auth, webhook endpoints | Run long AI reasoning in request threads |
| Ingestion (package) | Message acceptance, normalization | Classify business meaning |
| Intelligence (LangGraph) | AI reasoning and recommendations | Send messages or change business records |
| Decisions (package) | Lead scoring, priority, SLA, routing, duplicate checks | Interpret complex language on its own |
| Work management (package) | Work-item persistence and lifecycle | Replace workflow orchestration |
| Temporal | Durable workflows, timers, approvals, escalations | Perform free-form LLM reasoning |
| Integrations (package) | Authorized external actions | Bypass approval and permission checks |
| Audit (package) | Immutable business event recording | Be bypassed by application code |
| PostgreSQL + pgvector | Source of truth, tenant-filtered vector retrieval | Replace workflow orchestration |

## 3. Separation of responsibilities

Three roles stay distinct:
- **LangGraph** — recommends (intents, entities, evidence, proposed work items).
- **Deterministic decision engine** — decides (lead score, qualification, priority, SLA, team, assignment, approval need).
- **Temporal** — executes (durable workflows, SLA timers, approval waits, escalation, retries).

The AI intelligence module never directly modifies business records or executes external actions.

## 4. Repository structure (modular monolith)

```
acli/
├── apps/          api (FastAPI), workers (queue + Temporal), web (Next.js)
├── acli/          core, db, identity, tenancy, ingestion, preprocessing,
│                  intelligence, decisions, work_management, approvals,
│                  workflows, integrations, audit, analytics
├── migrations/    Alembic environment and versioned migrations
├── evals/         Labelled datasets, Promptfoo configs, regression tests
├── infra/         Docker, AWS, Terraform
├── docs/          source, analysis, architecture, decisions, implementation, testing
├── tests/         Unit, integration, end-to-end
├── docker-compose.yml, .env.example, Makefile, README.md
```

**Dependency rule:** Packages depend downward only — apps use packages; intelligence never imports integrations, so the AI graph cannot send messages or change records. Each package exposes a small public interface; other packages do not import its internals.

## 5. Processing stages (end-to-end lifecycle)

1. **Communication ingestion** — receive, authenticate, verify tenant, validate payload, preserve original, store attachment, create normalized communication, publish outbox event (same transaction).
2. **Normalization and conversation management** — common schema, customer identity resolution, conversation association, deduplication.
3. **Event-driven processing** — transactional outbox publisher, queue, workers, idempotent consumers.

## 6. Data model highlights

Core tables (all tenant-owned with `organization_id`):
`organizations`, `users`, `roles`, `teams`, `team_members`, `customers`, `channel_identities`, `integrations`, `communications`, `conversations`, `attachments`, `processing_runs`, `detected_intents`, `extracted_entities`, `retrieved_evidence`, `work_items`, `leads`, `support_tickets`, `issues`, `opportunities`, `approvals`, `workflow_executions`, `assignments`, `sla_records`, `notifications`, `audit_logs`, `outbox_events`.

Supporting tables: `work_item_communications`, `processed_events`, `work_item_status_history`, `proposed_actions`, `external_record_links`, tenant configuration tables, knowledge documents.

Conventions: UUID primary keys, readable business IDs (LEAD-1001), UTC `timestamptz`, `organization_id` on every tenant table, row-level security, optimistic locking (`row_version`) on work items and leads, Alembic migrations, no destructive schema changes without a safe two-step migration.

## 7. Intent taxonomy (13 intents, tenant-configurable)

| Intent | Specialist | Work-item type | Default team |
|--------|-----------|----------------|--------------|
| NEW_SALES_LEAD | Lead | LEAD | Sales / BD |
| CUSTOMER_SUPPORT | Support | SUPPORT_TICKET | Support |
| COMPLAINT | Complaint | COMPLAINT | Customer Success |
| SERVICE_UPGRADE | Upgrade | UPGRADE_OPPORTUNITY | Account Mgmt / Sales |
| CROSS_SELL | Upgrade | UPGRADE_OPPORTUNITY | Account Mgmt / Sales |
| BUG_REPORT | Technical | BUG_REPORT | Engineering |
| FEATURE_REQUEST | Technical | FEATURE_REQUEST | Product Management |
| CHANGE_REQUEST | Project | CHANGE_REQUEST | Project Management |
| PROJECT_QUERY | Project | PROJECT_ENQUIRY | Project Team |
| BILLING_REQUEST | Billing / admin | BILLING_REQUEST | Finance |
| ADMIN_REQUEST | Billing / admin | GENERAL_REQUEST | General Operations |
| GENERAL_ENQUIRY | Billing / admin | GENERAL_REQUEST | General Operations |
| SPAM | None | None (quarantine) | Review queue |

## 8. Lead scoring (deterministic, rules engine)

Score out of 100, computed by rules engine (never the LLM):
- Requirement clarity: 20
- Budget information: 20
- Buying intent: 20
- Timeline: 15
- Company fit: 15
- Engagement: 10

Unknown budget/timeline stored as `UNKNOWN`; not negative evidence. Qualification threshold is tenant-configurable; `UNSCORED` when unset. Individual score factors stored in `lead_score_factors`; historical score runs preserved.

## 9. Temporal workflows

| Workflow | Started by | Responsibility |
|----------|-----------|----------------|
| ProcessCommunicationWorkflow | Queue worker | Runs AI graph as activity, persists work items, starts one lifecycle workflow per item |
| WorkItemLifecycleWorkflow | ProcessCommunicationWorkflow | Assignment, SLA timers, reminders, escalation, closure, reopening |
| ApprovalWorkflow | Lifecycle workflow (child) | Creates approval request, waits for decision/expiry, records decision |
| IntegrationActionWorkflow | Lifecycle workflow (child) | Runs approved external action with retries and reconciliation |

Activities perform DB and external operations; workflow definitions contain no network or DB calls. Activities that create records or send messages are idempotent.

## 10. Security baseline (summary)

- OAuth 2.0 / OIDC authentication; local non-production dev adapter.
- RBAC + resource-level permissions; authorization enforced in backend, never frontend.
- PostgreSQL RLS with non-owner application role; `FORCE ROW LEVEL SECURITY`; tenant context set per transaction.
- Secrets in environment / AWS Secrets Manager; no hardcoded credentials.
- TLS in transit; encryption at rest.
- Prompt-injection protection; untrusted content delimited; no write tools in reasoning nodes.
- Tenant-filtered vector retrieval; organization_id never from model output.
- Append-only audit logs; no automatic customer data training.
- No automatic outbound customer messages; human approval required.

## 11. Observability

- Langfuse: LLM traces, tokens, cost, latency, model/prompt/schema versions.
- OpenTelemetry: API latency, queue delay, worker failures, DB performance, external API errors.
- Structured application logging; CloudWatch integration in production.

4. **Preprocessing** — HTML cleaning, PDF/DOCX/XLSX extraction, OCR, transcription, malware scan; original preserved.
5. **AI intelligence (LangGraph)** — context initialization, message understanding, multi-intent detection, context retrieval, specialist analysis, validation, confidence assessment, work-item recommendations.
6. **Decision engine** — lead scoring, qualification, priority, SLA, team routing, employee assignment, duplicate verification, work-item creation.
7. **Human review and approval** — review queue, approval centre, approve/reject/revise bound to action version.
8. **Workflow execution (Temporal)** — lead/support/bug/upgrade lifecycles, SLA timers, escalation, retry and recovery, closure.
9. **External integrations** — CRM, email replies, notifications (only after approval + permission check).
10. **Dashboard and administration** — unified inbox, metrics, SLA monitoring, audit trail, tenant configuration.
11. **Resolution and feedback** — closure, reopening, customer feedback, AI improvement data.

| Redis | Cache and transient coordination | Hold authoritative business records |
| Redis Streams | Asynchronous at-least-once event delivery | Own business workflow state |
| AWS S3 (local adapter in dev) | Attachment storage | Serve executable content |
| Langfuse | AI traces and evaluation | Replace the business audit database |
| OpenTelemetry | Infrastructure telemetry | Store customer workflow state |
