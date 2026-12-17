# Reviewer evidence map

| Requirement | Implementation / evidence | Verification |
|---|---|---|
| A: stages, teams, precedence, assumptions | lifecycle_design.md, decisions.md, src/route.py, config/rules.yaml | test_quality.py, test_combined.py, test_submission.py |
| B1: five extracts | src/extract.py | missing-schema regression |
| B2: validation, dedup, relinking, rejects, score | src/clean.py, src/route.py, output/record_lineage.csv | test_quality.py, test_contact.py, test_final.py, test_submission.py, test_validation_hardening.py |
| B3: one stage/team, priority, reason | src/route.py | routing fixtures and verifier |
| B4: warehouse and nine queues | src/load.py | queue coverage, relational reference checks |
| B5: idempotency and stage counts | src/pipeline.py, src/load.py, output/pipeline.log | repeat all tables and CSV exports regression |
| C: five SQL answers | sql/analytics.sql, sql/results.md, output/analytics | independent Python aggregates in src/verify.py |
| D: tests and operations | tests/, README.md, decisions.md | failure protection, rule history and rollback tests |

Run `python -m src.review` from the project root. The dashboard is optional. Windows and interactive browser checks are not certified by the Linux test run. Multi-file crash atomicity, scheduled execution and alert delivery are not implemented.
