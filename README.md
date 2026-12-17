# CRM360 — Customer Lifecycle ETL
Local Python/SQLite pipeline and optional Streamlit dashboard. Ensure the five supplied CSVs are in data/raw.

```powershell
python -m pip install -r requirements.txt
python -m src.pipeline --reference-date 2026-11-16
python -m pytest -q
python -m streamlit run app.py
```

Outputs: output/customer_lifecycle.csv, rejected_records.csv, data_quality_report.csv, nine team queues, analytics/query_1.csv through query_5.csv, pipeline.log and crm.db. SQL results are generated from your inputs, not fabricated. Run twice and compare counts. The simulator is read-only. Snapshot identity is reference date plus rule configuration and input hashes; same-date same-rule same-input reruns replace that snapshot. No public deployment. Submit only in your own private repository and add the assigned reviewer. Review generated results and understand the rules before submitting.

## Operations
Schedule the CLI nightly with an explicit date and a single writer. Alert on nonzero exit, missing inputs, unusual row counts/reject rates, duplicate IDs or broken references. The local pipeline builds in staging, verifies before atomic database replacement and publishes CSVs individually with rollback on ordinary publication errors. Stop the dashboard before running on Windows. Production should use backups and a transactional release pointer for all outputs. A stale output/.pipeline.lock after a crash must only be removed after confirming no writer is running. Retain dated rule configurations and snapshots; changing thresholds creates a new rule fingerprint. Currency is assumed uniform USD; no FX conversion. First valid email row wins conflicting fields except disqualification and earliest creation; review merges. No fuzzy matching. Dashboard revenue is historical order value, not forecast revenue. 

## Submission verification
Run `python -m pytest -q` and `python -m src.verify` after generating outputs. The latter checks actual data reconciliation, queue coverage, SQL results and relationship integrity, and writes a verification report. Repeat the pipeline with the same reference date and verify again. Keep raw data and generated customer records private; do not deploy publicly. The tests use synthetic fixtures, not company records. AI assistance: ChatGPT helped draft the implementation, tests and dashboard; the candidate should review and be able to explain all assumptions and code.

## Decision intelligence lab
Open Decision lab in the dashboard for next actions, competing service/renewal needs and a no-new-events forward workload scenario. See docs/decision_lab.md for assumptions. This is advisory and does not modify official queues.

## Reviewer quick run
From a clean checkout with Python dependencies installed, run `python -m src.review` (pipeline, tests and verification). The reference date is fixed to the assignment date. Stop Streamlit before rebuilding. See `docs/decisions.md` for assumptions. SQL semantic checks independently aggregate cleaned warehouse records; they do not establish that every business assumption is correct. Existing legacy snapshots have no input fingerprint and are retained. A failed staging run leaves the previous database untouched; ordinary publication errors trigger rollback; a process crash or rollback failure can still leave mixed exports, so rerun and verify before use.

## Record lineage
`output/record_lineage.csv` contains one disposition per raw CSV data row (source row starts at 2, counting the header as row 1), with canonical lead ID for accepted or merged rows. Duplicate field conflicts are listed in the audit. See `sql/results.md` for the five actual query results. Stop dashboard readers before publication.
