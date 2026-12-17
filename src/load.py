import json, sqlite3, hashlib, os, re, shutil
from contextlib import closing
from pathlib import Path
import pandas as pd
import yaml
from src.config import ROOT, IDS, TEAMS
from src.extract import extract
from src.clean import parse_date, clean
from src.route import route


def _build(root=ROOT, reference=None):
    root = Path(root)
    c = yaml.safe_load((root / "config/rules.yaml").read_text(encoding="utf-8"))
    today = parse_date(reference or str(c["reference_date"]))
    out = root / "output"
    out.mkdir(exist_ok=True)
    raw = extract(root)
    tables, rejects, audit, mapping = clean(raw, today, c)
    lifecycle = route(tables, today, c)
    lineage = []
    rejected_rows = {(r.table, r.source_row): r.reason for r in rejects.itertuples()}
    merged_rows = {
        (r.table, r.source_row): r.reason
        for r in audit.itertuples()
        if r.reason.startswith("merged into ")
    }
    for k in IDS:
        for n, r in enumerate(raw[k].to_dict("records"), 2):
            key = (k, n)
            rid = r[IDS[k]].strip()
            parent = rid if k == "leads" else r["lead_id"].strip()
            status = (
                "rejected" if key in rejected_rows else "merged" if key in merged_rows else "clean"
            )
            lineage.append(
                dict(
                    table=k,
                    source_row=n,
                    raw_record_id=rid,
                    canonical_lead_id="" if status == "rejected" else mapping.get(parent, ""),
                    disposition=status,
                    reason=rejected_rows.get(key, merged_rows.get(key, "accepted")),
                )
            )
    lineage = pd.DataFrame(lineage)
    reconciliation = {}
    for k in IDS:
        rejected = int((rejects.table == k).sum())
        merged = int(((audit.table == k) & audit.reason.str.startswith("merged into ")).sum())
        reconciliation[k] = {
            "raw": len(raw[k]),
            "clean": len(tables[k]),
            "rejected": rejected,
            "merged": merged,
        }
        if len(raw[k]) != len(tables[k]) + rejected + merged:
            raise RuntimeError(f"Row reconciliation failed: {k}")
    assert len(lifecycle) == len(tables["leads"]) and lifecycle.lead_id.is_unique
    assert set(lifecycle.team) <= set(TEAMS)
    for k in IDS:
        if k != "leads":
            assert set(tables[k].lead_id) <= set(lifecycle.lead_id)
    input_version = hashlib.sha256(
        b"".join(
            hashlib.sha256((root / "data/raw" / f"{k}.csv").read_bytes()).digest() for k in IDS
        )
    ).hexdigest()[:16]
    version = hashlib.sha256(json.dumps(c, sort_keys=True, default=str).encode()).hexdigest()[:12]
    with closing(sqlite3.connect(out / "crm.db")) as db, db:
        for k, v in {
            **tables,
            "lifecycle": lifecycle,
            "rejects": rejects,
            "audit": audit,
            "record_lineage": lineage,
            "lead_mapping": pd.DataFrame(
                list(mapping.items()), columns=["raw_lead_id", "canonical_lead_id"]
            ),
        }.items():
            v.to_sql(k, db, if_exists="replace", index=False)
        snap = lifecycle.assign(
            reference_date=today.isoformat(), rule_version=version, input_version=input_version
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS snapshots AS SELECT *, CAST(NULL AS TEXT) reference_date, CAST(NULL AS TEXT) rule_version FROM lifecycle WHERE 0"
        )
        if "input_version" not in [r[1] for r in db.execute("PRAGMA table_info(snapshots)")]:
            db.execute("ALTER TABLE snapshots ADD COLUMN input_version TEXT")
        db.execute(
            "DELETE FROM snapshots WHERE reference_date=? AND rule_version=? AND input_version=?",
            (today.isoformat(), version, input_version),
        )
        snap.to_sql("snapshots", db, if_exists="append", index=False)
        (out / "analytics").mkdir(exist_ok=True)
        for i, q in enumerate((root / "sql/analytics.sql").read_text(encoding="utf-8").split(";"), 1):
            if q.strip():
                pd.read_sql_query(q, db).to_csv(out / "analytics" / f"query_{i}.csv", index=False)
    (out / "team_queues").mkdir(exist_ok=True)
    (root / "data/cleaned").mkdir(exist_ok=True)
    for k, v in tables.items():
        v.to_csv(root / "data/cleaned" / f"{k}.csv", index=False)
    for team in TEAMS:
        lifecycle[lifecycle.team == team].sort_values(
            ["priority", "score", "lead_id"], ascending=[True, False, True]
        ).to_csv(
            out / "team_queues" / f'{re.sub(r"[^a-z0-9]+","_",team.lower()).strip("_")}.csv',
            index=False,
        )
    for name, v in [
        ("customer_lifecycle", lifecycle),
        ("rejected_records", rejects),
        ("data_quality_report", audit),
        ("record_lineage", lineage),
    ]:
        v.to_csv(out / f"{name}.csv", index=False)
    log = {
        "reference_date": today.isoformat(),
        "rule_version": version,
        "input_version": input_version,
        "raw": {k: len(v) for k, v in raw.items()},
        "clean": {k: len(v) for k, v in tables.items()},
        "rejects": len(rejects),
        "audit_events": len(audit),
        "routed": len(lifecycle),
        "status": "success",
        "stages": {"extract": {k: len(v) for k, v in raw.items()}, "clean_dedupe_reject": reconciliation, "score_route": len(lifecycle), "load": {k: len(v) for k, v in tables.items()}},
        "reconciliation": reconciliation,
    }
    (out / "pipeline.log").write_text(json.dumps(log, indent=2))
    print(json.dumps(log, indent=2))
    return lifecycle


def publish_files(files, backup):
    backup.mkdir()
    previous = []
    changed = []
    for i, (source, dest) in enumerate(files):
        saved = backup / str(i) if dest.exists() else None
        if saved is not None:
            shutil.copy2(dest, saved)
        previous.append((source, dest, saved))
    try:
        for source, dest, saved in previous:
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, dest)
            changed.append((dest, saved))
    except Exception:
        for dest, saved in reversed(changed):
            if saved is None:
                dest.unlink(missing_ok=True)
            else:
                os.replace(saved, dest)
        raise
