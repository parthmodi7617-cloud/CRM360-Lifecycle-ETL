import shutil
import pandas as pd
import pytest
from src.pipeline import ROOT, run, clean, route
from test_quality import fixture, D, C


def setup(root):
    (root / "data/raw").mkdir(parents=True)
    for k, v in fixture(order=("2026-01-01", "2026-11-20")).items():
        v.to_csv(root / "data/raw" / f"{k}.csv", index=False)
    for folder in ("config", "sql"):
        shutil.copytree(ROOT / folder, root / folder)


def test_failed_build_preserves_database(tmp_path):
    setup(tmp_path)
    run(tmp_path, str(D))
    db = tmp_path / "output/crm.db"
    before = db.read_bytes()
    (tmp_path / "sql/analytics.sql").write_text("SELECT * FROM missing_table;")
    with pytest.raises(Exception):
        run(tmp_path, str(D))
    assert db.read_bytes() == before
    assert not (tmp_path / "output/.pipeline.lock").exists()


def test_earliest_contract():
    raw = fixture(order=("2026-01-01", "2027-01-01"))
    other = raw["orders"].iloc[0].copy()
    other["order_id"] = "O2"
    other["contract_end_date"] = "2026-11-20"
    raw["orders"] = pd.concat([raw["orders"], other.to_frame().T], ignore_index=True)
    t, *_ = clean(raw, D, C)
    r = route(t, D, C).iloc[0]
    assert r.lifecycle_stage == "Renewal" and r.renewal_days == 4


def test_semantic_gate_rejects_wrong_sql(tmp_path):
    setup(tmp_path)
    run(tmp_path, str(D))
    db = tmp_path / "output/crm.db"
    before = db.read_bytes()
    p = tmp_path / "sql/analytics.sql"
    p.write_text(p.read_text().replace("SUM(lifetime_value)", "SUM(lifetime_value)*2"))
    with pytest.raises(RuntimeError, match="Quality gate"):
        run(tmp_path, str(D))
    assert db.read_bytes() == before
