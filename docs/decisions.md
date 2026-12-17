# Decisions and business questions

These are proposed assumptions, not company requirements.

| Decision | Business question |
|---|---|
| 30-day renewal and onboarding windows; urgent renewal within 7 days | What are actual renewal and onboarding SLAs? |
| Enterprise threshold 500 employees; unknown size goes to Inside Sales | What defines enterprise accounts and who reviews unknown sizes? |
| 90-day engagement window, MQL 30 and SQL 60 | What activity history and conversion thresholds are validated by sales? |
| High or escalated unresolved customer tickets override renewal | Should other ticket severities block outreach? |
| Earliest active contract end defines account renewal | Should separate subscriptions instead create separate tasks? |
| Lifetime value is sum of valid historical order amounts, not predicted future revenue | Are refunds, currencies and recurring revenue available? |
| Disqualified contacts remain visible but outreach is suppressed | Which team owns suppression and consent? |
| Missing or invalid email is not a merge key; retain identifiable leads with flags | Is email mandatory for contact eligibility? |
| Valid normalized email is the deduplication key; retain source-ID mapping | Can shared emails represent different people? |

Trade-offs: deterministic batch rebuild in SQLite rather than distributed processing; no external APIs. Planned operational design: nightly scheduler, count reconciliation, reject-rate alerts, atomic publication and versioned rules with dated snapshots. Staged validation and atomic database replacement are implemented; scheduler and alert delivery remain proposals. With more time, validate scoring against conversion outcomes and support contract-level queues.

## Implementation limitations
Local full refresh, not incremental; database replacement is atomic after staged validation; CSV publication is individually atomic with best-effort rollback on ordinary errors, not crash-atomic across all outputs. First valid email record wins conflicts except earliest creation and disqualification. Missing/invalid contact fields are audited; name-only identity is retained. Phone validation is syntactic, not deliverability. Currency assumed USD. Snapshots keyed by date, config fingerprint and input fingerprint; same key reruns replace snapshot. Production should archive immutable input manifests and use a transactional release pointer for all outputs.

Lineage uses CSV record ordinal plus header, not physical line number for multiline fields. Duplicate conflicts are audited without changing the first-record policy. Rollback assumes files are writable and no concurrent readers; a process crash requires rerun and verification.
