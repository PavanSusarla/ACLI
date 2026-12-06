# Lead Scoring Engine - Deterministic Rules, Out of 100

The LLM extracts facts only; this engine calculates scores from configurable weights. Unknown budget/timeline are stored as UNKNOWN and are not negative evidence (neutral default).

Scoring factors (architecture defaults, tenant-configurable):
- Requirement clarity: 20 points
- Budget information: 20 points
- Buying intent: 20 points
- Timeline: 15 points
- Company fit: 15 points
- Engagement: 10 points
Total: 100 points

Unknown budget/timeline stored as UNKNOWN; not negative evidence.
Each factor stays within its max_points. Score = sum of latest run factors. Historical score runs preserved.
Qualification threshold is tenant-configurable; UNSCORED when unset.

