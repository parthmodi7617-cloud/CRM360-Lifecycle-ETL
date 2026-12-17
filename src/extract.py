import pandas as pd
from src.config import IDS

REQUIRED = {
    "leads": "lead_id first_name last_name email phone company company_size industry country source lead_status created_date owner",
    "activities": "activity_id lead_id activity_type activity_date",
    "opportunities": "opp_id lead_id stage amount close_date",
    "orders": "order_id lead_id order_date amount contract_end_date",
    "tickets": "ticket_id lead_id opened_date status severity",
}

def extract(root):
    """Fail clearly on missing files or required columns; never publish partial inputs."""
    result = {}
    for name in IDS:
        path = root / "data/raw" / f"{name}.csv"
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
        missing = set(REQUIRED[name].split()) - set(frame.columns)
        if missing:
            raise ValueError(f"{name}: missing columns {sorted(missing)}")
        result[name] = frame
    return result
