# CRM360: Customer Lifecycle ETL

A local Python and SQLite pipeline that cleans five CRM extracts, assigns each lead a lifecycle stage and team, and writes one work queue per team. A Streamlit dashboard is optional.

## Quick start

Python 3.12 recommended. The five CSV files go in `data/raw/`.

```
python -m pip install -r requirements.txt
python -m src.review
```

`src.review` runs the tests, the pipeline (reference date 2026-11-16) and the output checks.

To run the steps separately:

```
python -m src.pipeline --reference-date 2026-11-16
python -m pytest -q
python -m src.verify
python -m streamlit run app.py
```

## Layout

| Path | Contents |
|---|---|
| `src/extract.py`, `clean.py`, `route.py`, `load.py` | Pipeline steps |
| `src/pipeline.py` | Command-line entry point |
| `config/rules.yaml` | Thresholds and weights |
| `docs/lifecycle_design.md` | Stages, teams and precedence |
| `docs/decisions.md` | Assumptions, trade-offs and limitations |
| `sql/analytics.sql`, `sql/results.md` | Analytics queries and results |
| `output/` | Team queues, rejects, lineage, warehouse and log |

## Running nightly

- Schedule the command with an explicit date and a single writer.
- Alert on a non-zero exit, missing inputs, unusual row counts or reject rates.
- The build is staged and verified before the database is replaced.
- CSV publication rolls back on ordinary errors but is not crash-safe across files, so rerun after a crash.
- Remove a stale `output/.pipeline.lock` only after confirming no run is active. Stop the dashboard first on Windows.

## Rule changes and history

Change `config/rules.yaml` and bump `version`. Snapshots are keyed by reference date, rule fingerprint and input fingerprint, so earlier results are kept.

## Optional dashboard

The decision lab is advisory and does not change the official queues. See `docs/decision_lab.md`.

## AI assistance

ChatGPT and Claude helped with the code, tests and documentation.

## Combined release

The modular implementation retains all nine dashboard workspaces. Contactless prospects are quarantined; valid phone-only leads remain eligible. Customers with valid order evidence remain routed for internal account obligations with outreach blocked. Proposal and Negotiation are P1; Qualification is P2. These are explicit business assumptions, not confirmed company policy. See `sql/results.md` for refreshed results. Stop Streamlit before rebuilding on Windows. Do not publish the supplied data or solution publicly.

## Submission edition checks

See `docs/requirement_traceability.md` for the requirement-to-code-to-test map. The run log contains extract, clean/dedupe/reject, score/route, load and verify counts. Missing required input columns fail before publication. For a fresh checkout, create a Python virtual environment, install requirements and run `python -m src.review` from the repository root. The optional dashboard can be launched afterwards. Gemini provided review suggestions in addition to ChatGPT and Claude assistance. Review and understand the decisions before submission.
