import os
import pandas as pd
import pytest
from src.pipeline import publish_files, run
from test_release import setup
from test_quality import D


def test_publication_rolls_back(tmp_path, monkeypatch):
    a, b, c, d = [tmp_path / x for x in "abcd"]
    a.write_text("new A")
    b.write_text("new B")
    c.write_text("old A")
    d.write_text("old B")
    replace = os.replace

    def fail(source, dest):
        if source == b:
            raise OSError("simulated publication failure")
        return replace(source, dest)

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        publish_files([(a, c), (b, d)], tmp_path / "backup")
    assert c.read_text() == "old A" and d.read_text() == "old B"


def test_lineage_covers_duplicate_and_orphan(tmp_path):
    setup(tmp_path)
    p = tmp_path / "data/raw/leads.csv"
    d = pd.read_csv(p, dtype=str, keep_default_na=False)
    duplicate = d.iloc[0].copy()
    duplicate["lead_id"] = "L999"
    duplicate["first_name"] = "Different"
    pd.concat([d, duplicate.to_frame().T]).to_csv(p, index=False)
    run(tmp_path, str(D))
    lineage = pd.read_csv(tmp_path / "output/record_lineage.csv")
    leads = lineage[lineage.table == "leads"]
    assert list(leads.disposition) == ["clean", "merged"]
    assert leads.canonical_lead_id.nunique() == 1
    audit = pd.read_csv(tmp_path / "output/data_quality_report.csv")
    assert audit.reason.str.contains("duplicate field conflicts").any()
