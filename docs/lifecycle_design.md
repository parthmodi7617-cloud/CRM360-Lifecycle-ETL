# Lifecycle design

Reference date: 2026-11-16 (runtime parameter). Evaluate the following rules in order; first match wins. A customer is a canonical lead with at least one valid order. An active contract has an end date on or after the reference date. Use the earliest active contract end date for account-level renewal; multiple contracts are evaluated for the earliest expiry.

| Stage | Entry condition | Team | Priority |
|---|---|---|---|
| Service | Customer with escalated or high-severity non-closed ticket | Service | P1 |
| Win-back | Customer with no active contract | Win-back | P2 |
| Renewal | Active customer whose earliest active contract ends within 30 days inclusive | Renewals | P1 if within 7 days, otherwise P2 |
| Onboarding | Active customer with first valid order within 30 days | Customer Success (Onboarding) | P2 |
| Active Customer | Remaining customer | Account Management | P3 |
| Disqualified | Noncustomer with Disqualified status | Marketing Nurture | P3, suppress outreach |
| Opportunity | Noncustomer with open opportunity | Enterprise Sales if size >= 500, otherwise Inside Sales | P1 for Proposal or Negotiation, otherwise P2 |
| Lost | Noncustomer with Lost status or closed-lost opportunity and no open opportunity | Reactivation | P3 |
| Dormant | Noncustomer with no activity in 90 days and lead age >= 90 days | Reactivation | P3 |
| SQL | Qualified status or score >= 60 | Enterprise Sales if size >= 500, otherwise Inside Sales | P2 |
| MQL | Score >= 30 | Marketing Nurture | P3 |
| Subscriber | Remaining clean lead | Marketing Nurture | P3 |

Customer obligations outrank acquisition signals; urgent service outranks renewal. Open opportunities outrank stale engagement and lost deals, but explicit disqualification suppresses sales outreach. Missing company size defaults to Inside Sales with a review flag. Each route records the matched condition, score and relevant evidence. Priority P1 is urgent, P2 actionable, P3 routine; suppressed rows are not outreach instructions.

Score valid unique activities in the trailing 90 days inclusive: web_visit 2, email_open 3, form_submit 10, call 12, meeting 20, demo_request 25. Cap at 100. Higher-intent interactions earn more; exclude future events. Score is a heuristic, not a probability. Use explicit stage membership for SQL-or-better analytics: SQL, Opportunity and all customer stages.

### Business confirmation before rollout

- Service before renewal: should a high-severity pending ticket block commercial outreach until resolved?
- Enterprise at 500 employees: is headcount the actual segmentation criterion, and who reviews unknown sizes?
- Renewal within 30 days, urgent within 7: what notice periods and SLAs apply?
- SQL at 60 and MQL at 30: do historical conversion rates support these thresholds?

Weights in `config/rules.yaml` distinguish passive visits (2) and opens (3) from explicit form submission (10), direct calls (12), meetings (20) and demo requests (25). The latter require progressively more intent or effort. An activity exactly 90 days old still counts and prevents dormancy. These are hypotheses to calibrate, not learned probabilities.

Contactless customers with valid order evidence retain their lifecycle owner and priority; outreach is blocked and the reason requests internal contact recovery. Confirm with stakeholders which alternative contact channels are available.
