from datetime import date
import pandas as pd
from src.decision_lab import decisions, horizon
from src.pipeline import ROOT, clean, route, IDS
import yaml


def test_decision_register_actual_fixture():
    cfg = yaml.safe_load((ROOT / "config/rules.yaml").read_text())
    today = date(2026, 11, 16)
    raw = {
        k: pd.read_csv(ROOT / "data/raw" / f"{k}.csv", dtype=str, keep_default_na=False)
        for k in IDS
    }
    tables, *_ = clean(raw, today, cfg)
    base = route(tables, today, cfg)
    a = decisions(tables, today, cfg, base)
    assert a.lead_id.is_unique and len(a) == len(base)
    assert a.team.tolist() == base.team.tolist()
    assert a.action.str.len().gt(0).all()
    assert (a.expiring_order_value >= 0).all()
    assert a.loc[a.service_renewal_conflict, "team"].eq("Service").all()
    assert horizon(tables, today, cfg, 0).empty
    assert set(horizon(tables, today, cfg, 30).lead_id) <= set(a.lead_id)
