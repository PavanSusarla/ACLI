# Qualification Engine

Qualification is tenant-configurable; UNSCORED when no threshold is set.

Qualification states:
- UNSCORED: No threshold configured for this tenant
- UNQUALIFIED: Score below tenant-defined threshold
- QUALIFIED: Score meets or exceeds tenant threshold

Rules:
- Qualification threshold is per-tenant, configured in organization settings
- No default threshold exists in the architecture (see open decision BD-01)
- Score is re-computed when new verified information arrives
- Unknown budget/timeline stored as UNKNOWN; not counted as negative evidence
- Each re-computation creates a new score_run; historical runs preserved

