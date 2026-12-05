# SLA Engine

SLA timers are tracked per work item, governed by work-item type and tenant configuration.

SLA types (configurable per tenant):
- First response deadline: Time within which a first response must be sent
- Resolution deadline: Time within which the work item must be resolved
- Escalation deadline: Time within which escalation must occur if no action taken

SLA tracking:
- Timers are driven by Temporal workflows
- Priority determines SLA timeline (see Priority engine)
- Account for priority, contractual commitments, business hours, holidays, time zones
- A ticket waiting for customer information may follow a different policy from one waiting for internal engineering
- Periodic sweep can reconcile and report missed deadlines
- On breach: manager receives escalation notification
- Paused states: SLA timer can be paused (e.g., waiting for customer response)

