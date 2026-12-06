# ADR-002: Defer live model inference

**Status:** Accepted by user for the current delivery stage  
**Date:** 2026-12-06

## Decision

ACLI will not send tenant communications to a live model or incur inference costs during the current project stage. In development and automated tests, a mock provider may be used only as a test double. Production inference remains disabled until a later approval closes the data-use, model, and budget decisions.

Amazon Bedrock in `ap-southeast-2` is reserved as the future provider candidate. Amazon Nova Micro is the initial model candidate, not an approved production model. No AWS credentials, Bedrock calls, or model costs are configured by this decision.

## Rationale

The user selected an inference budget of ₹0 and asked to continue the other milestones without making an irreversible provider commitment. This preserves the validated output contract and processing-run ledger while keeping external data sharing out of the active runtime.

## Consequences

- Live inference and model-backed extraction are unavailable until separately approved.
- A test mock cannot be selected in production configuration.
- Model provider, model ID, data-use terms, retention, fallback behavior, and cost ceilings remain future deployment decisions.
- Region `ap-southeast-2` and Nova Micro remain candidates only; availability and compliance must be rechecked when Bedrock work starts.
- Continue the rest of the project with deterministic rules and tenant-approved human workflows.

## Revisit when

Security, Legal, and the pilot tenant approve data-use terms and a production model, and the user approves a nonzero inference budget.
