# Documentation Audit — ACLI

**Source documents reviewed (copied unchanged into `docs/source/`):**

| # | Document | Format | Status |
|---|----------|--------|--------|
| 1 | ACLI Product Requirements Document (PRD) | .docx | Read in full |
| 2 | ACLI_Platform_Architecture | .docx | Read in full |
| 3 | ACLI_Platform_Architecture | .pptx | Not extractable (binary slides); content assumed to mirror .docx |
| 4 | ACLI Low-Level Design (LLD) | .docx | Read in full |
| 5 | ACLI AI LLM Design Specification | .docx | Read in full |
| 6 | ACLI Lead Data Schema | .docx | Read in full |
| 7 | ACLI Platform Flowchart | .pdf | Read in full (text layer) |
| 8 | End-to-end flowchart.png | .png | Image; not machine-readable here |
| 9 | Use case diagram.png | .png | Image; not machine-readable here |

## 1. Confirmed requirements

These are stated explicitly and consistently across the PRD, architecture, LLD, AI specification and lead schema. They form the binding implementation contract.

| ID | Requirement | Source | Priority |
|----|-------------|--------|----------|
| C-01 | Multi-tenant B2B SaaS; tenant isolation with RBAC and PostgreSQL RLS | PRD, Arch §19, LLD | Must |
| C-02 | Four v1 workflows: new sales lead, support request, bug report, service upgrade | PRD §2.4, Arch §2.2 | Must |
| C-03 | 13-intent taxonomy, configurable per tenant; do not reduce to four categories | Arch Table 16, AI Spec §13 | Must |
| C-04 | One communication can generate multiple linked work items, one per intent | PRD WI-1, Arch §9.2 | Must |
| C-05 | AI recommends; deterministic business rules decide; Temporal executes; humans control sensitive actions | PRD principle, Arch §3.3 | Must |
| C-06 | No LLM call inside the webhook/ingestion request; acknowledge only after durable persistence | PRD ING-4, Arch §4 | Must |
| C-07 | Original communication preserved unchanged; AI results stored separately | PRD ING-2, LLD | Must |
| C-08 | Transactional outbox: communication + outbox event in one transaction | PRD, Arch §6 | Must |
| C-09 | Idempotent consumers; at-least-once queue delivery assumed | Arch §6.5, §18 | Must |
| C-10 | Lead scoring is rules-engine calculation out of 100; LLM extracts facts only | Lead Schema §33, Arch §9.4 | Must |
| C-11 | Unknown budget/timeline stored as UNKNOWN; not negative evidence | Lead Schema §35, AI Spec §7 | Must |
| C-12 | Qualification threshold is tenant-configurable; NO default defined; UNSCORED when unset | Lead Schema §40, AI Spec §89 | Must |
| C-13 | Lead qualification enum: UNSCORED, UNQUALIFIED, QUALIFIED | Lead Schema table | Must |
| C-14 | Lead stages: NEW, CONTACTED, QUALIFIED, PROPOSAL, CONVERTED, LOST, DISQUALIFIED | Lead Schema table | Must |
| C-15 | Work-item types: LEAD, SUPPORT_TICKET, COMPLAINT, BUG_REPORT, FEATURE_REQUEST, CHANGE_REQUEST, PROJECT_ENQUIRY, UPGRADE_OPPORTUNITY, BILLING_REQUEST, GENERAL_REQUEST | Arch §9.2, LLD | Must |
| C-16 | Specialist nodes run only for detected intents, in parallel, writing separate outputs | Arch §8.6, AI Spec §14 | Must |
| C-17 | Evidence for every extracted value: value, confidence, evidence quote, source reference | Lead Schema §10, AI Spec §164 | Must |
| C-18 | Human review triggers: low confidence on high-impact decision, invalid output after retry, ambiguous identity/duplicate, conflicting signals, sensitive data, intent outside v1 workflows | AI Spec §90 | Must |
| C-19 | Approval required for proposals, discounts, scope changes, closing critical complaints | PRD APR-1, Arch Table 26 | Must |
| C-20 | Approval bound to one action version; reject/expire/revise cleanly | PRD APR-2, Arch principle | Must |
| C-21 | Temporal owns durable workflows: timers, approvals, retries, escalations, recovery; no DB/network calls in workflow definitions | Arch §12, LLD | Must |
| C-22 | Activities that create records/send messages are idempotent | Arch §18.1, LLD | Must |
| C-23 | UUID primary keys, UTC timestamps, organization_id on every tenant table | LLD conventions | Must |
| C-24 | Non-owner application DB role; FORCE ROW LEVEL SECURITY; tenant context per transaction | Arch R10 | Must |
| C-25 | Prompt-injection protection: untrusted content delimited, no write tools in reasoning nodes, schema-constrained output | Arch §19.1, AI Spec §114 | Must |
| C-26 | Tenant-filtered pgvector retrieval; organization_id on every query | Arch §8.5, AI Spec §104 | Must |
| C-27 | Audit trail for every processed communication: model/prompt/schema versions, intents, entities, decisions, approvals | PRD AUD-1, Arch §15.7 | Must |

## 2. Proposed requirements (need confirmation)

Items marked "proposed" in the source documents. These are recommendations, not agreed decisions, and must be confirmed before being treated as binding.

| ID | Item | Source | Status |
|----|------|--------|--------|
| P-01 | Orchestration ordering: worker starts Temporal, which runs the AI graph (vs worker runs LangGraph directly) | Arch R1, LLD open decision | Open |
| P-02 | Context retrieval (D) runs before specialist analysis (E) | Arch R2, AI Spec pipeline table | Open |
| P-03 | Complete intent → node → work-item → team routing map (includes complaint, cross-sell, feature, change, project, billing, admin) | Arch R3 | Open |
| P-04 | Graph state uses reducers for shared lists (parallel writes) | Arch R4 | Open |
| P-05 | Idempotency key scope: (tenant, communication, intent instance, operation) | Arch R5 | Open |
| P-06 | Per-conversation serialization (database advisory lock or per-conversation Temporal workflow) | Arch R6 | Open |
| P-07 | Unknown scoring baseline: Option A (documented neutral default, e.g. 5/20 budget) vs Option B (score known factors only + completeness) | Arch R7 | Open |
| P-08 | Additional tables: work_item_communications, work_item_status_history, processed_events, proposed_actions, external_record_links, config tables, knowledge documents | Arch R9 | Open |
| P-09 | Prompt storage: repository files with semantic version + changelog | AI Spec §44 | Open |
| P-10 | Lead number format LEAD-1001 unique per organization | LLD conventions | Open |
| P-11 | Spam, complaints, feature requests, change requests, billing, general enquiries create basic work items for triage until full workflows ship | AI Spec §16 | Open |

## 3. Contradictions between documents

| # | Contradiction | Documents involved | Resolution approach |
|---|---------------|-------------------|---------------------|
| CT-01 | PRD milestone table M4 says "LangGraph intent classification (single intent)" while architecture/AI spec require 13 intents and multi-intent detection from the start. | PRD milestone table vs Arch Table 16 / AI Spec §13 | Implement full 13-intent multi-intent from the start (binding per architecture). Treat PRD M4 single-intent note as superseded. |

## 4. Missing implementation details

| # | Detail | Source | Impact |
|---|--------|--------|--------|
| MI-01 | Numeric NFR targets (latency, availability, recovery, accuracy, cost) | PRD §31, Arch R15 | Cannot size infrastructure or set SLA targets; mark as open, use safe defaults locally. |
| MI-02 | LLM provider, model per node, fallback models | AI Spec open decisions | Build provider-independent adapter; stub for local dev; document credential dependency. |
| MI-03 | Embedding model, chunking method, retrieval parameters | AI Spec open decisions | Build pgvector adapter with tenant filter; dimension/model configurable. |
| MI-04 | Confidence thresholds per intent and tenant | AI Spec open decisions | Make configurable; no hardcoded thresholds; human review on low confidence. |
| MI-05 | Qualification threshold value | Lead Schema §40 | Tenant setting; UNSCORED default. |
| MI-06 | Identity provider (OIDC) selection | Arch open decisions | Local dev adapter (non-production) + OIDC adapter interface. |
| MI-07 | CRM selection and field mapping | Lead Schema open decisions | Integration interface defined; no CRM implementation in v1 MVP. |
| MI-08 | Prompt text storage location and version release process | AI Spec §44 | Repository files with semantic version; no tenant-editable config in v1. |
| MI-09 | Temporal Cloud vs self-hosted | Arch R16 | Self-hosted Temporal via Docker Compose locally. |
| MI-10 | Languages supported in v1 | AI Spec open decisions | English default; language detection still performed. |

## 5. Unresolved business decisions (blockers if not defaulted safely)

These cannot be safely defaulted without changing business semantics. They are recorded as open decisions and do not block independent technical work.

| # | Decision | Why it cannot be defaulted | Recorded in |
|---|----------|---------------------------|-------------|
| BD-01 | Lead qualification threshold (per tenant or per product?) | Changes which leads are QUALIFIED; a default would invent business policy | open-decisions.md |
| BD-02 | LLM provider and models | Data agreements, cost, privacy; provider choice is a business/compliance decision | open-decisions.md |
| BD-03 | Identity provider / OIDC issuer | Customer identity and SSO policy | open-decisions.md |
| BD-04 | CRM integration target | Determines integration scope | open-decisions.md |
| BD-05 | Numeric SLA/latency/availability targets | Operational commitments | open-decisions.md |

## 6. Security implications

| # | Implication | Source | Control |
|---|-------------|--------|---------|
| S-01 | Cross-tenant data exposure | PRD, Arch §19 | RLS, non-owner role, FORCE RLS, tenant-scoped queries, vector retrieval filter |
| S-02 | Prompt injection via messages/attachments/retrieved docs | Arch §19.1, AI Spec §114 | Delimited untrusted blocks, no write tools in graph, schema-constrained output, backend re-authorization |
| S-03 | LLM bypassing authorization | Core principle | All state changes through service layer with permission checks; AI never acts directly |
| S-04 | Unauthorized outbound messages | PRD non-goal, AI Spec §121 | No automatic customer sending; human approval required |
| S-05 | Attachment malware | PRD PRE-1, Arch §7.1 | Scan before processing, type/size limits, isolated worker |
| S-06 | SSRF via external links | Arch §19 | No arbitrary link following; SSRF protection |
| S-07 | Secrets leakage | PRD rule 6, Arch §19 | AWS Secrets Manager, env vars, no hardcoded credentials |
| S-08 | Audit tampering | PRD AUD-1 | Append-only audit_logs, no update/delete on audit rows |
| S-09 | Sensitive data in prompts/traces | AI Spec §43, §141 | Data minimisation, redaction before prompts and traces |

## 7. Dependencies between features

| # | Depends on | Enables | Notes |
|---|-----------|---------|-------|
| D-01 | Repository foundation (Milestone 0) | All milestones | Docker Compose, config, logging, health |
| D-02 | Identity + tenancy (Milestone 1) | Ingestion, AI, work items | Tenant context required on every write |
| D-03 | Website ingestion (Milestone 2) | Asynchronous processing | First channel |
| D-04 | Transactional outbox + queue (Milestone 3) | AI intelligence | Decouples API from LLM |
| D-05 | LangGraph intelligence (Milestone 4) | Decision engine | Produces intents/entities/evidence |
| D-06 | Decision engine (Milestone 5) | Work-item creation | Scores, priority, SLA, routing, duplicate check |
| D-07 | Temporal workflows (Milestone 6) | Work-item lifecycle | Durable execution, SLA timers, approvals |
| D-08 | Dashboard/frontend (Milestone 7) | Employee actions | Consumes API |
| D-09 | Gmail integration (Milestone 9) | Second channel | OAuth, message sync |
| D-10 | Security review + tenant isolation tests (Milestone 10) | Production readiness | Cross-tenant negative tests |

## 8. Audit conclusion

The source documentation is coherent on the core architecture (separation of recommendation/decision/execution, outbox pattern, linked work items, human control, RLS, 13-intent taxonomy). The main gaps are numeric targets, provider/identity/CRM selections, and a handful of proposed refinements (R1–R16) that need team confirmation. No requirement requires inventing business rules; open business decisions are recorded in `open-decisions.md` and defaulted only where the technical default does not change business semantics.

| CT-02 | Architecture scoring example gives unknown budget 5/20 and unknown timeline 5/15 (pulling score down), but the stated principle is "unknown is not negative evidence." | Arch Table 21 vs Lead Schema §35 / AI Spec §7 | Follow Lead Schema/AI Spec principle: UNKNOWN is not negative. Record as open decision (P-07) with Option A as safe default (documented neutral default, factors shown as unknown). |
| CT-03 | Architecture §3.4 describes both "worker starts LangGraph directly" and "worker starts Temporal which invokes LangGraph." | Arch §3.4 | Treat as unresolved (P-01). Adopt R1 (worker → Temporal → AI graph as activity) for Milestone 0/1 since it gives one retry/recovery point; revisit at LLD sign-off. |
| CT-04 | Architecture §8 places context retrieval after specialist nodes; end-to-end scenario and AI Spec pipeline table place retrieval before specialists. | Arch §8 vs AI Spec pipeline table / R2 | Adopt retrieval before specialists (P-02) since specialists need evidence. |
| CT-05 | PRD says "Unknown budget and timeline are not automatically negative" but the illustrative scoring table awards 5/20 and 5/15 for unknowns. | PRD Milestone 5 vs Arch Table 21 | Follow PRD principle; scoring defaults are tenant-configurable and open (P-07). |
| CT-06 | Lead qualification: Lead Schema example shows score 65 with qualification UNSCORED because no threshold exists; no default threshold is defined anywhere. | Lead Schema §109 / §40 | No default threshold; qualification remains UNSCORED until tenant configures one. Record as open decision. |

| C-28 | No automatic training on customer data | PRD non-goal, Arch §15.4 | Must |
| C-29 | Website form ingestion endpoint (name, email, phone, company, subject, message, attachments, consent) | PRD ING-1, Milestone 2 | Must |
| C-30 | First critical acceptance test: website enquiry → ingestion → outbox → Temporal → LangGraph → scoring → duplicate check → work item → assignment → dashboard → employee action → closure → dedupe on redelivery | PRD §11 | Must |

| 10 | User flows by role.png | .png | Image; not machine-readable here |

Existing skeleton repository at `apps/api`, `apps/workers`, `apps/web` contains only configuration files (`.env.example`, `docker-compose.yml`, `Makefile`, `pyproject.toml`, `README.md`); no application code exists yet.
