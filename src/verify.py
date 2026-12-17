"""Independent checks on the generated local artifacts."""

import json, sqlite3
from contextlib import closing
from collections import Counter
from datetime import date, timedelta
import yaml
import pandas as pd
from src.pipeline import ROOT, IDS, TEAMS


def verify(root=ROOT):
    out = root / "output"
    log = json.loads((out / "pipeline.log").read_text(encoding="utf-8"))
    checks = {}
    with closing(sqlite3.connect(out / "crm.db")) as db:
        d = pd.read_sql_query("select * from lifecycle", db)
        checks["unique_and_complete_routing"] = (
            d.lead_id.is_unique
            and len(d) == log["clean"]["leads"]
            and d.team.isin(TEAMS).all()
            and d.priority.isin(["P1", "P2", "P3"]).all()
            and d.reason.fillna("").str.strip().ne("").all()
        )
        for k in IDS:
            raw = len(pd.read_csv(root / "data/raw" / f"{k}.csv"))
            clean = db.execute(f"select count(*) from {k}").fetchone()[0]
            reject = db.execute('select count(*) from rejects where "table"=?', (k,)).fetchone()[0]
            merged = db.execute(
                'select count(*) from audit where "table"=? and reason like ?', (k, "merged into %")
            ).fetchone()[0]
            checks[k + "_reconciled"] = raw == clean + reject + merged
            if k != "leads":
                checks[k + "_references"] = (
                    db.execute(
                        f"select count(*) from {k} c left join leads l on c.lead_id=l.lead_id where l.lead_id is null"
                    ).fetchone()[0]
                    == 0
                )
        lineage = pd.read_sql_query("select * from record_lineage", db)
        checks["lineage_exact_coverage"] = not lineage.duplicated(
            ["table", "source_row"]
        ).any() and all(
            set(lineage.loc[lineage.table == k, "source_row"]) == set(range(2, log["raw"][k] + 2))
            for k in IDS
        )
        checks["lineage_dispositions"] = all(
            int(((lineage.table == k) & (lineage.disposition == status)).sum())
            == log["reconciliation"][k][field]
            for k in IDS
            for status, field in [
                ("clean", "clean"),
                ("merged", "merged"),
                ("rejected", "rejected"),
            ]
        )
        checks["lineage_parent_integrity"] = set(
            lineage.loc[lineage.disposition != "rejected", "canonical_lead_id"]
        ) <= set(d.lead_id)
        import re

        expected_files = {
            re.sub(r"[^a-z0-9]+", "_", team.lower()).strip("_") + ".csv": team for team in TEAMS
        }
        queues = {p.name: p for p in (out / "team_queues").glob("*.csv")}
        actual = []
        valid = set(queues) == set(expected_files)
        for name, team in expected_files.items():
            if name not in queues:
                continue
            q = pd.read_csv(queues[name], dtype=str, keep_default_na=False)
            if not {"lead_id", "team"} <= set(q.columns):
                valid = False
                continue
            valid = valid and q.team.eq(team).all()
            actual.extend(zip(q.lead_id, q.team))
        expected = list(zip(d.lead_id.astype(str), d.team.astype(str)))
        checks["nine_queues_exact_coverage"] = (
            valid
            and Counter(actual) == Counter(expected)
            and len({k for k, v in actual}) == len(actual)
        )
        queries = [q for q in (root / "sql/analytics.sql").read_text(encoding="utf-8").split(";") if q.strip()]
        for i, q in enumerate(queries, 1):
            try:
                pd.testing.assert_frame_equal(
                    pd.read_csv(out / "analytics" / f"query_{i}.csv"),
                    pd.read_sql_query(q, db),
                    check_dtype=False,
                )
                checks[f"query_{i}_matches_database"] = True
            except AssertionError:
                checks[f"query_{i}_matches_database"] = False
        checks["five_queries"] = len(queries) == 5
        # Independent Python aggregation of warehouse records, not SQL replay.
        records = d.to_dict("records")
        orders = pd.read_sql_query("select * from orders", db).to_dict("records")
        tickets = pd.read_sql_query("select * from tickets", db).to_dict("records")
        today = date.fromisoformat(log["reference_date"])
        cfg = yaml.safe_load((root / "config/rules.yaml").read_text(encoding="utf-8"))
        end = (today + timedelta(days=cfg["renewal_days"])).isoformat()
        values = Counter()
        high = Counter()
        renewing = set()
        for o in orders:
            values[o["lead_id"]] += o["amount"]
            if today.isoformat() <= o["contract_end_date"] <= end:
                renewing.add(o["lead_id"])
        for t in tickets:
            if t["severity"] == "High" and t["status"] != "Closed":
                high[t["lead_id"]] += 1
        q1, q2, q3, q4, q5 = [
            pd.read_csv(out / "analytics" / f"query_{i}.csv") for i in range(1, 6)
        ]
        checks["semantic_stage_counts"] = dict(zip(q1.lifecycle_stage, q1.leads)) == dict(
            Counter(r["lifecycle_stage"] for r in records)
        )
        checks["semantic_team_counts"] = {
            (r.team, r.priority): r.leads for r in q2.itertuples()
        } == dict(Counter((r["team"], r["priority"]) for r in records))
        checks["semantic_renewal_value"] = (
            abs(float(q3.iloc[0, 0]) - sum(values[k] for k in renewing)) < 0.005
        )
        totals = Counter(r["source"] for r in records)
        qualified = Counter(
            r["source"]
            for r in records
            if r["lead_id"] in values or r["lifecycle_stage"] in ("SQL", "Opportunity")
        )
        checks["semantic_source_share"] = len(q4) == len(totals) and all(
            r.leads == totals[r.source]
            and abs(r.sql_or_better_pct - 100 * qualified[r.source] / totals[r.source]) <= 0.005001
            for r in q4.itertuples()
        )
        expected = {k: (values[k], v) for k, v in high.items() if k in values}
        checks["semantic_ticket_ranking"] = {
            r.lead_id: (r.lifetime_value, r.high_open_tickets) for r in q5.itertuples()
        } == expected and q5.lifetime_value.is_monotonic_decreasing
        checks["database_integrity"] = db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    report = {k: bool(v) for k, v in checks.items()}
    (out / "verification.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"{sum(report.values())}/{len(report)} checks passed")
    return all(report.values())


if __name__ == "__main__":
    raise SystemExit(0 if verify() else 1)
