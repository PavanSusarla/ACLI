# Priority Engine

Priority is determined by configurable policy, not by the LLM.

Priority levels (configurable per tenant):
- Critical: Production outage affecting customers
- High: Major customer complaint
- Medium: New lead or feature request
- Low: General or non-urgent enquiry

Rules:
- Priority policy is per-tenant, configured in organization settings
- AI may recommend urgency and explain why; final priority follows configurable policy
- Priority determines SLA timeline (see SLA engine)
- Priority routing: Critical -> escalate immediately; High -> assign to on-call; Medium/Normal -> standard queue; Low -> best-effort queue

