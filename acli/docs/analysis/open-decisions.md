# Open Decisions — ACLI

Decisions that the source documentation leaves open, cannot be safely defaulted without changing business semantics, or require a business/compliance choice. Each entry records the decision needed, why it is open, the safe technical default (where one exists without changing semantics), and the owner/forum needed to close it.

Format: `BD-xx` = business decision (cannot be defaulted), `TD-xx` = technical decision (safe default proposed), `AD-xx` = architecture decision (recorded in ADRs).

## Business decisions (cannot be safely defaulted)

### BD-01 — Lead qualification threshold
**Question:** What score makes a lead QUALIFIED, and is the threshold per tenant or per product?
**Source:** Lead Data Schema §40, §109; Architecture R7
**Why it cannot be defaulted:** A default threshold would invent commercial policy and directly change which leads become QUALIFIED.
**Safe technical default:** Qualification remains `UNSCORED` until the tenant configures a threshold. No numeric threshold is hardcoded.
**Owner:** Product / first pilot tenant.
**Status:** Open.

### BD-02 — LLM provider and models
**Question:** Which LLM provider(s) and model(s) are allowed, under what data agreements, and which model per node/fallback?
**Source:** AI LLM Design Specification open decisions; Architecture R16
**Why it cannot be defaulted:** Data-use terms, privacy, cost and compliance depend on the provider.
**Decision (2026-12-06):** Defer model calls and inference spend. Development may use a test-only mock provider. Amazon Bedrock in `ap-southeast-2` is the future production-provider candidate, with Amazon Nova Micro as the initial model candidate; neither is approved for tenant data or configured with credentials.
**Owner:** Security + Legal + pilot tenant.
**Status:** Deferred by user; revisit after data-use terms, model assessment, and budget approval. See ADR-002.

### BD-03 — Identity provider / OIDC

### BD-04 — CRM integration target
**Question:** Which CRM (HubSpot / Salesforce / other) and which lead fields sync both ways?
**Source:** Lead Data Schema open decisions §117; Architecture §13
**Why it cannot be defaulted:** Determines integration scope and field mapping.
**Safe technical default:** Integration interface (`BaseConnector`) defined; CRM adapter not implemented in v1 MVP. Local dev uses a labeled test adapter.
**Owner:** Product / pilot tenant.
**Status:** Open.

### BD-05 — Numeric SLA / latency / availability / recovery targets
**Question:** Required uptime, RPO/RTO, receipt-to-work-item latency, minimum per-intent precision/recall, max AI cost per communication.
**Source:** PRD §31; Architecture R15 / Table 46
**Why it cannot be defaulted:** These are operational commitments made to customers.
**Safe technical default:** No numeric targets hardcoded; metrics are instrumented and exposed on the dashboard for the pilot baseline to set targets.
**Owner:** Delivery / pilot tenant.
**Status:** Open.

### BD-06 — Embedding model, chunking method, retrieval parameters
**Question:** Which embedding model, chunking strategy, and pgvector index parameters?
**Source:** AI LLM Design Specification open decisions; Architecture R11
**Why it cannot be defaulted:** Affects retrieval quality and cost; should be validated on labelled data.
**Safe technical default:** pgvector with tenant-filtered similarity search; model/dimension/chunk size configurable via settings.
**Owner:** AI engineering.
**Status:** Open.

### BD-07 — Confidence thresholds per intent and tenant
**Question:** At what confidence does an intent or extraction go to human review?
**Source:** AI LLM Design Specification §89, open decisions

## Technical decisions (safe defaults proposed)

### TD-01 — Orchestration ordering (R1)
**Decision:** Worker starts Temporal; Temporal runs the AI graph as an activity, then starts one lifecycle workflow per work item.
**Rationale:** Gives one place for retries/recovery and acknowledges the Redis Stream message after Temporal accepts the work.
**Status:** Proposed (adopted provisionally for Milestone 0–1; revisit at LLD sign-off). Recorded in ADR-001.

### TD-02 — Retrieval before specialist analysis (R2)
**Decision:** Context retrieval (node D) runs before specialist analysis (node E).
**Rationale:** Specialists need retrieved evidence (e.g. previous dashboard incidents).
**Status:** Proposed (adopted provisionally).

### TD-03 — Unknown scoring baseline (R7, Option A)
**Decision:** Unknown factors receive a documented neutral default score; factors are shown as unknown, not as negative evidence.
**Rationale:** Preserves the "unknown is not negative" principle while keeping the score calculable.
**Status:** Proposed (adopted provisionally). Exact points per factor are tenant-configurable.

### TD-04 — Graph state parallel writes (R4)
**Decision:** Specialists write to separate state keys; shared lists use reducers.
**Rationale:** Prevents parallel branches from overwriting each other.
**Status:** Proposed (adopted provisionally).

### TD-05 — Idempotency key scope (R5)
**Decision:** Inbound: (tenant, integration account, external message ID). Work items: (tenant, communication, intent instance, operation).
**Status:** Proposed (adopted provisionally).

### TD-06 — Per-conversation serialization (R6)
**Decision:** Serialize the decision step per conversation/customer (e.g. per-conversation Temporal workflow or DB advisory lock); re-check open items inside the lock.
**Rationale:** Stream delivery does not guarantee conversation-level serialization; two messages for one conversation can still race, so enforce ordering in application state.
**Status:** Proposed (adopted provisionally for Milestone 6).

### TD-07 — Additional tables (R9)
**Decision:** Add work_item_communications, work_item_status_history, processed_events, proposed_actions, external_record_links, config tables, knowledge documents.
**Status:** Proposed (adopted provisionally; implemented as migrations in Milestone 0–1).

### TD-08 — Prompt storage (R9 in AI spec)
**Decision:** Prompts live in the repository (`acli/intelligence/prompts/`) as files with semantic version and changelog.
**Status:** Proposed (adopted provisionally).

### TD-09 — Lead number format
**Decision:** Readable IDs (LEAD-1001, COMM-1001, WI-001) unique per organization, in addition to UUID primary keys.
**Status:** Proposed (adopted provisionally).

### TD-10 — Temporal deployment
**Decision:** Self-hosted Temporal via Docker Compose locally; Temporal Cloud option for production (R16).
**Status:** Proposed (adopted provisionally).

### TD-11 — Vector retrieval
**Decision:** Tenant-filtered pgvector similarity search with `organization_id` filter on every query; iterative index scans (pgvector 0.8.0+).
**Status:** Proposed (adopted provisionally; recall tests to be added).

## Architecture decisions (ADRs)

| ADR | Title | Location | Status |
|-----|-------|----------|--------|
| ADR-001 | Technology and runtime decisions | `docs/decisions/ADR-001-technology-and-runtime-decisions.md` | Draft (this sprint) |
| ADR-002 | (planned) Database schema and RLS design | `docs/decisions/` | Pending |
| ADR-003 | (planned) LangGraph graph and prompt design | `docs/decisions/` | Pending |
| ADR-004 | (planned) Temporal workflow and activity design | `docs/decisions/` | Pending |

## How to close an open decision

1. Record the decision in `docs/decisions/` as an ADR.
2. Update this file to mark the item closed with the ADR reference.
3. If the decision changes code or configuration, update `docs/implementation/project-status.md` and the traceability matrix.
4. Do not hardcode a value for a business decision (BD-xx) while it remains open.

**Why it cannot be defaulted:** Risk tolerance varies by tenant and intent.
**Safe technical default:** Thresholds are tenant-configurable; no numeric threshold hardcoded. Low-confidence results route to human review by default when a threshold is unset and confidence cannot be established.
**Owner:** AI engineering / pilot tenant.
**Status:** Open.

**Question:** Which OAuth 2.0 / OIDC issuer do tenants use for employee sign-in?
**Source:** Architecture open decisions; PRD authentication section
**Why it cannot be defaulted:** Identity is a tenant security/compliance decision.
**Safe technical default:** Local dev authentication adapter explicitly labeled non-production (see ADR-001). OIDC adapter interface built but not wired to a real issuer.
**Owner:** Security / tenant IT.
**Status:** Open.
