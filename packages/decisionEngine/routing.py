# Routing Engine

Employee and team assignment based on configurable rules.

Assignment rules (configurable per tenant):
- Within the team, consider: membership, skills, workload, availability, customer ownership, existing account manager, round-robin policy, business hours and working calendar
- A bug on an existing project should preferably go to the responsible project engineering team
- Assignment can be overridden by an employee with a recorded reason
- Overrides are audited (who, when, why)

Team routing (configurable per tenant):
- New sales lead -> Sales / Business Development team
- Service upgrade -> Account Management / Sales team
- Customer support -> Support team
- Bug report -> Engineering team (consider project ownership)
- Feature request -> Product Management team
- Project enquiry -> Project team
- Billing request -> Finance team
- General enquiry -> General Operations team

