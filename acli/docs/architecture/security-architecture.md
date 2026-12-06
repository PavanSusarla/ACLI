# Security Architecture — ACLI

## 1. Security principles

- Security is a core product requirement, not a final optional task.
- Never trust the frontend for permission enforcement; authorization is enforced in the backend.
- Never allow an LLM-generated recommendation to bypass backend authorization.
- No customer-facing outbound message is sent without required human approval.
- AI recommends; deterministic rules decide; Temporal executes; humans control sensitive actions.

## 2. Authentication

| Layer | Mechanism | Notes |
|-------|-----------|-------|
| Employee sign-in | OAuth 2.0 / OIDC | Local dev adapter (non-production) in Milestone 1; OIDC adapter interface for production |
| Session handling | Secure bearer tokens | `SECRET_KEY` for signing; never hardcoded |
| Connector auth | OAuth 2.0 / provider tokens | Stored in AWS Secrets Manager (production) / env (dev) |
| Service-to-service | Internal API keys / Temporal namespace | Least privilege |

## 3. Authorization

- Role-Based Access Control (RBAC) + resource-level permissions.
- Tenant context derived from the authenticated token, never from a request field.
- Backend enforces authorization on every endpoint; frontend visibility is only a convenience.
- Tenant admin can configure categories, intents, teams, routing, SLA, approvals, channels, AI settings, retention.

## 4. Tenant isolation and data protection

- Every tenant-owned table carries `organization_id`.
- PostgreSQL Row-Level Security (RLS) enforces tenant separation at the database layer.
- Application runs with a **non-owner, unprivileged database role** so RLS cannot be bypassed by ordinary connections.
- `FORCE ROW LEVEL SECURITY` set on tenant tables so table owners cannot bypass RLS.
- Tenant context set per transaction; pooled connections cannot leak context between tenants.
- Tenant-filtered vector retrieval: `organization_id` filter on every pgvector query; RLS as a second layer.
- Composite foreign keys including `organization_id` (proposed hardening) prevent cross-tenant references even through bugs.
- Cross-tenant access tested automatically (tenant-isolation tests).

## 5. Secrets management

- No hardcoded API credentials (technology rule #6).
- `SECRET_KEY`, `ENCRYPTION_KEY`, DB credentials, provider credentials via environment variables / AWS Secrets Manager.
- `.env.example` contains no real credentials; `.env` is gitignored.

## 6. Encryption

- In transit: HTTPS / TLS for all external and internal service communication.
- At rest: AWS KMS-backed encryption for RDS and S3 (production); local dev equivalent where available.
- Field encryption key (`ENCRYPTION_KEY`) for sensitive fields where required.

## 7. Prompt injection and untrusted content

- All incoming communications, attachments, and retrieved documents are untrusted data.
- Untrusted content is delivered to the model in delimited blocks (`<message>`, `<retrieved_records>`), separated from trusted system instructions and tenant configuration.
- Reasoning nodes have **no write-capable tools**; tools are read-only (customer lookup, history search, knowledge search).
- Output is schema-constrained (Pydantic structured outputs); free-text parsing not allowed.
- Every output validated: schema, evidence quote present in source, enumeration against tenant taxonomy.
- Retrieved text is evidence only; instructions inside retrieved documents raise a guardrail flag and route to review.
- Prompt-injection cases included in the adversarial evaluation set.

## 8. Attachment and file security

- Validate file type, enforce size limits, scan for malware before processing (integration point).
- Store attachments in S3 with safe keys; never serve executable content.
- Extract text in an isolated worker.
- SSRF protection: no arbitrary link following or downloading unrestricted external resources.

## 9. Audit logging

- Append-only `audit_logs`; no update or delete permission on audit rows.
- Every processed communication audited: original reference, normalized version, model/prompt/schema versions, intents, entities, evidence references, confidence, validation result, decision result, created work-item IDs, routing decisions, approvals/overrides, external actions, resolution/closure.
- Audit events published through the transactional outbox.

## 10. Approval and human control

- Approval required for: proposals, discounts, scope changes, closing critical complaints.
- Each approval bound to one action version; reject/expire/revise handled cleanly.
- Employees can correct AI-extracted values with a recorded reason; overrides are audited.
- Sensitive data deletion is an authorized human action.

## 11. Error handling and observability

- Secure error handling: no stack traces or sensitive data leaked to clients; correlation IDs in errors.
- Sensitive-data redaction before prompts and before Langfuse traces are stored.
- Structured logging; OpenTelemetry telemetry; Langfuse AI traces with retention/access rules aligned to tenant data.

## 12. Security testing

- Tenant-isolation tests (cross-tenant negative tests).
- RBAC tests.
- Prompt-injection adversarial tests.
- Security review before production launch.
