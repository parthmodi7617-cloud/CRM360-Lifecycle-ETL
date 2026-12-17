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
| Missing or invalid email is not a merge key; keep the lead if it has a valid phone | Is email mandatory for contact eligibility? |
| Valid normalized email is the deduplication key; retain source-ID mapping | Can shared emails represent different people? |
| A prospect with neither valid email nor phone is quarantined; a lead with a syntactically valid order is retained for account obligations, with outreach blocked | Is there another contact channel we should accept? |
| Open opportunities in Proposal or Negotiation are P1; Qualification is P2 | Should deal amount or close date also set priority? |

Trade-offs: deterministic batch rebuild in SQLite rather than distributed processing; no external APIs. Planned operational design: nightly scheduler, count reconciliation, reject-rate alerts, atomic publication and versioned rules with dated snapshots. Staged validation and atomic database replacement are implemented; scheduler and alert delivery remain proposals. With more time, validate scoring against conversion outcomes and support contract-level queues.

## Implementation limitations
Local full refresh, not incremental; database replacement is atomic after staged validation; CSV publication is individually atomic with best-effort rollback on ordinary errors, not crash-atomic across all outputs. Lowest valid source lead ID wins email conflicts (lexical tie-break on raw fields for repeated IDs), except earliest creation and disqualification. Missing/invalid contact fields are audited; contactless prospects are rejected with their children; contactless customers with valid order evidence are retained for internal contact recovery. Phone validation is syntactic, not deliverability. Currency assumed USD. Snapshots keyed by date, config fingerprint and input fingerprint; same key reruns replace snapshot. Production should archive immutable input manifests and use a transactional release pointer for all outputs.

Lineage uses CSV record ordinal plus header, not physical line number for multiline fields. Duplicate conflicts are audited under the stable source-ID policy. Rollback assumes files are writable and no concurrent readers; a process crash requires rerun and verification.

## Submission scope and operational details

The CLI is the assessed deliverable; `app.py` and `src/decision_lab.py` are optional read-only demonstrations of the business usefulness of the queues. They are not dependencies of the core routing logic. The assessment specifies 4–6 hours; prioritize reviewing the CLI and written decisions rather than the optional interface. No claim is made that all iterations fit that timebox.

Identity uses normalized valid email only. Phone-only contacts remain separate because shared telephone numbers can represent different people. The lowest valid source lead ID is the survivor, independent of source row order; missing fields are filled, earliest creation retained, and disqualification wins. A trusted update timestamp would improve conflict resolution. Original CSV ordinals are retained for lineage. All four child tables are mapped to the surviving ID before child validation. A repeated child ID keeps the first valid row and quarantines subsequent rows with the reason. Invalid parents without an accepted mapping cause explicit child rejection. Missing owner is audited, missing source becomes Unknown, and future activities are quarantined. No contact method is an assumed prospect rejection policy, not a confirmed business requirement. Valid order evidence protects customer obligations; outreach is blocked until contact recovery. Order evidence is checked for ID, amount and chronology before child deduplication; conflicting repeated order IDs still require source review.

Nightly production proposal: at 02:00 local business time, land all five files in an immutable dated input folder, then run the CLI with the business date as an explicit parameter. Permit one writer; stop readers during local publication. Alert on nonzero exit, missing file/column, any failed verification, raw count dropping more than 20% versus last successful comparable run, or rejection rate exceeding 5% or twice its recent baseline. These numerical thresholds are proposed starting points, not implemented alert delivery. Retain last successful release and investigate rejects before retrying. Archive inputs, rule YAML and run metadata; when SQL threshold changes from 60 to 70, update config and version, retain old snapshot keys and compare results without rewriting earlier rule versions. Same input/date/rule key is replaced intentionally. A process crash during multi-file publication still requires operator recovery; ordinary exceptions are rolled back.

Email validation supports common ASCII dot-atom addresses and DNS-style domain labels; quoted or internationalized addresses are outside this dataset policy. Amounts accept nonnegative USD decimal strings with optional leading dollar sign, correctly grouped thousands and up to two fractional digits. Scientific notation and misplaced symbols are rejected. These are syntactic checks, not deliverability or currency conversion.
