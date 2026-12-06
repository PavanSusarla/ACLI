# Data Flow — ACLI

## 1. Ingestion flow (synchronous, no LLM)

1. Customer submits website enquiry form (name, email, phone, company, subject, message, attachments, consent).
2. FastAPI webhook endpoint receives the payload.
3. Endpoint authenticates the source, verifies the tenant associated with the connector, validates required fields and payload size, and checks idempotency (tenant + channel + provider message ID).
4. Original payload is preserved unchanged; attachments are stored via the S3 abstraction (local adapter in dev).
5. A normalized `communication` record and an `outbox_events` row are written in **one database transaction**.
6. API returns an acknowledgement (communication ID) without waiting for AI inference.
7. The outbox publisher picks up pending events and appends them to a Redis Stream (local Redis in development; private TLS-enabled Redis in production).

## 2. Asynchronous processing flow

1. A worker consumes the queue message (at-least-once delivery; consumer is idempotent).
2. The worker starts a Temporal `ProcessCommunicationWorkflow` with a deterministic workflow ID (tenant + communication + pipeline version).
3. Temporal runs activities in order:
   - Preprocessing (extract text, clean HTML/quoted text, malware scan).
   - LangGraph intelligence graph (as an activity).
   - Decision engine (scoring, priority, SLA, routing, duplicate check).
   - Work-item creation.
4. Temporal starts one `WorkItemLifecycleWorkflow` child per created work item.
5. Each lifecycle workflow manages assignment, SLA timers, reminders, escalation, and closure.

## 3. LangGraph intelligence flow

1. **Context initialization** — load tenant settings, customer profile, previous communications, existing leads/tickets, routing configuration (authorized context only).
2. **Message understanding** — language, topic, customer type, new vs follow-up, urgency, sentiment, sensitive-info flag, attachment indicators.
3. **Multi-intent detection** — one intent record per business intent, each with evidence and confidence (13-intent taxonomy, tenant-configurable).
4. **Context retrieval** — tenant-filtered pgvector retrieval from customer profile, previous communications, leads, tickets, project docs, service catalogue, pricing, policies.
5. **Specialist analysis** — only specialists for detected intents run, in parallel, writing separate structured outputs (lead, support, complaint, technical, project, upgrade, billing/admin).
6. **Structured output validation** — Pydantic schema validation; tenant taxonomy check; evidence references must belong to the authorized run and quote text must occur in its source; missing fields are listed; invalid output is retried once then routed to human review.
7. **Confidence assessment** — combines model confidence, schema validity, evidence completeness, independent checks, history; low confidence → human review.
8. **Work-item recommendations** — proposed work items with next actions (recommendation only; decision engine decides).

## 4. Decision engine flow (deterministic, no LLM)

1. Lead scoring from extracted facts (rules engine, out of 100, per-factor storage).
2. Qualification against tenant threshold (`UNSCORED` when unset).
3. Priority and SLA from configurable policy.
4. Team routing and employee assignment (membership, skills, workload, availability, account ownership).
5. Duplicate verification — check tenant, customer identity, open work items, company/product, requirement similarity, time window, lifecycle state. AI similarity alone never merges.
6. Work-item creation — one work item per intent, each with independent ownership, priority, SLA, audit history.
7. Approval need determination (proposals, discounts, scope changes, critical complaint closure).

## 5. Approval and execution flow

1. Human review queue surfaces items requiring review (low confidence, invalid output, ambiguous identity, conflicting signals, sensitive data, intent outside v1 workflows).
2. Approver sees original message, extracted values with evidence quotes, suggested action, business impact; approves / rejects / revises with reason.
3. Approval is bound to one action version; changes after approval invalidate the old approval.
4. Temporal `ApprovalWorkflow` waits for decision or expiry, applies expiry policy, records the decision.
5. Approved actions execute via Temporal activities (idempotent) through the integration service, after permission check.
6. No automatic customer-facing outbound message; human approval required.

## 6. Event and audit flow

Every event carries: event ID, tenant ID, event type, entity ID, correlation ID, causation ID, timestamp, schema version, payload. Correlation/causation IDs trace work items from one communication to the same processing run. Audit logs record actor, action, entity, detail, timestamp; append-only; no update/delete.

## 7. Failure and recovery flow

- Duplicate webhook delivery → deduplicated by idempotency key.
- Worker crash → the Redis consumer group leaves the message pending; another worker claims it and resumes idempotently. Transient failures are retried up to `REDIS_STREAM_MAX_DELIVERIES`, then moved to the dead-letter stream.
- Redis unavailable → the outbox event stays pending; it is published when Redis is available again.
- Repeated event processing failure → after `REDIS_STREAM_MAX_DELIVERIES`, the event moves to the dead-letter stream for operator review and explicit replay.
- LLM timeout/invalid output → bounded retries, then fallback or human review.
- Database failure → transaction rolled back; ingestion retried.
- CRM/provider unavailable → integration activity retried with backoff; reconcile on external record ID.
- Approval rejected/expired → associated action stopped; expiry policy applied.
