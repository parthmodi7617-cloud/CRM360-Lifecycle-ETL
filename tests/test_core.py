from datetime import date
import pandas as pd
import pytest
from src.pipeline import email, phone, amount, parse_date, route, ROOT
import yaml


def test_clean_fields():
    assert email(" A@EXAMPLE.COM ") == "a@example.com"
    assert email("bad") == ""
    assert phone("+91 1234567890") == "+911234567890"
    assert amount("$1,200.50") == 1200.5
    assert parse_date("16/11/2026") == date(2026, 11, 16)
    with pytest.raises(ValueError):
        amount("-1")


def test_routing_precedence():
    c = yaml.safe_load((ROOT / "config/rules.yaml").read_text())
    t = {
        "leads": pd.DataFrame(
            [
                dict(
                    lead_id="L",
                    email="a@example.com",
                    phone="1234567890",
                    company_size=1000,
                    lead_status="Qualified",
                    created_date="2026-11-01",
                )
            ]
        ),
        "activities": pd.DataFrame(columns=["lead_id", "activity_date", "activity_type"]),
        "orders": pd.DataFrame(
            [dict(lead_id="L", order_date="2026-11-01", contract_end_date="2026-11-20", amount=100)]
        ),
        "opportunities": pd.DataFrame(columns=["lead_id", "stage"]),
        "tickets": pd.DataFrame([dict(lead_id="L", status="Open", severity="High")]),
    }
    assert route(t, date(2026, 11, 16), c).iloc[0].team == "Service"
    t["tickets"].loc[0, "status"] = "Closed"
    assert route(t, date(2026, 11, 16), c).iloc[0].team == "Renewals"
    t["orders"] = t["orders"].iloc[:0]
    assert route(t, date(2026, 11, 16), c).iloc[0].team == "Enterprise Sales"
