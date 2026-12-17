from datetime import date
import pandas as pd
import pytest
import yaml
from src.pipeline import ROOT, IDS, clean, route, run, email, phone, amount, parse_date

D = date(2026, 11, 16)
C = yaml.safe_load((ROOT / "config/rules.yaml").read_text())
COLS = {
    "leads": "lead_id first_name last_name email phone company company_size industry country source lead_status created_date owner",
    "activities": "activity_id lead_id activity_type activity_date",
    "opportunities": "opp_id lead_id stage amount close_date",
    "orders": "order_id lead_id order_date amount contract_end_date",
    "tickets": "ticket_id lead_id opened_date status severity",
}


def fixture(
    status="New", size="500", created="2026-11-01", order=None, ticket=None, opp=None, activities=0
):
    rows = {k: [] for k in IDS}
    rows["leads"] = [
        dict(
            zip(
                COLS["leads"].split(),
                [
                    "L",
                    "A",
                    "B",
                    "a@example.com",
                    "1234567890",
                    "Co",
                    size,
                    "Tech",
                    "IN",
                    "Website",
                    status,
                    created,
                    "",
                ],
            )
        )
    ]
    if order:
        rows["orders"] = [
            dict(
                order_id="O",
                lead_id="L",
                order_date=order[0],
                contract_end_date=order[1],
                amount="$100",
            )
        ]
    if ticket:
        rows["tickets"] = [
            dict(
                ticket_id="T",
                lead_id="L",
                opened_date="2026-11-10",
                status=ticket[0],
                severity=ticket[1],
            )
        ]
    if opp:
        rows["opportunities"] = [
            dict(opp_id="P", lead_id="L", stage=opp, amount="100", close_date="2026-11-15")
        ]
    rows["activities"] = [
        dict(
            activity_id=str(i),
            lead_id="L",
            activity_type="demo_request",
            activity_date="2026-11-15",
        )
        for i in range(activities)
    ]
    return {k: pd.DataFrame(v, columns=COLS[k].split()) for k, v in rows.items()}


@pytest.mark.parametrize(
    "kwargs,stage,team",
    [
        ({}, "Subscriber", "Marketing Nurture"),
        ({"activities": 2}, "MQL", "Marketing Nurture"),
        ({"activities": 3}, "SQL", "Enterprise Sales"),
        ({"status": "Qualified", "size": "499"}, "SQL", "Inside Sales"),
        ({"status": "Qualified", "size": ""}, "SQL", "Inside Sales"),
        ({"opp": "Proposal"}, "Opportunity", "Enterprise Sales"),
        ({"status": "Lost"}, "Lost", "Reactivation"),
        ({"created": "2026-08-01"}, "Dormant", "Reactivation"),
        ({"status": "Disqualified", "opp": "Proposal"}, "Disqualified", "Marketing Nurture"),
        ({"order": ("2026-01-01", "2026-11-15")}, "Win-back", "Win-back"),
        ({"order": ("2026-01-01", "2026-11-16")}, "Renewal", "Renewals"),
        ({"order": ("2026-11-01", "2027-01-01")}, "Onboarding", "Customer Success (Onboarding)"),
        ({"order": ("2026-01-01", "2027-01-01")}, "Active Customer", "Account Management"),
        ({"order": ("2026-01-01", "2026-11-15"), "ticket": ("Open", "High")}, "Service", "Service"),
        (
            {"order": ("2026-01-01", "2027-01-01"), "ticket": ("Escalated", "Low")},
            "Service",
            "Service",
        ),
        (
            {"order": ("2026-01-01", "2027-01-01"), "ticket": ("Closed", "High")},
            "Active Customer",
            "Account Management",
        ),
    ],
)
def test_routes(kwargs, stage, team):
    t, *_ = clean(fixture(**kwargs), D, C)
    r = route(t, D, C).iloc[0]
    assert (r.lifecycle_stage, r.team) == (stage, team)
    assert r.reason
    assert r.priority in ["P1", "P2", "P3"]


@pytest.mark.parametrize(
    "s,expected", [(" A@EXAMPLE.COM ", "a@example.com"), ("bad", ""), ("a@b", ""), ("", "")]
)
def test_email(s, expected):
    assert email(s) == expected


@pytest.mark.parametrize("s", ["-1", "NaN", "Infinity", "abc"])
def test_bad_amount(s):
    with pytest.raises(ValueError):
        amount(s)


@pytest.mark.parametrize("s", ["2026-11-16", "16/11/2026", "16-Nov-2026"])
def test_dates(s):
    assert parse_date(s) == D


@pytest.mark.parametrize("s", ["123", "abc123456789", ""])
def test_bad_phone(s):
    assert phone(s) == ""


def test_merge_and_orphan():
    raw = fixture(
        activities=1, opp="Proposal", order=("2026-01-01", "2027-01-01"), ticket=("Open", "High")
    )
    dup = raw["leads"].iloc[0].copy()
    dup["lead_id"] = "L2"
    raw["leads"] = pd.concat([raw["leads"], dup.to_frame().T], ignore_index=True)
    for k in IDS:
        if k != "leads":
            raw[k].loc[0, "lead_id"] = "L2"
    orphan = raw["activities"].iloc[0].copy()
    orphan["activity_id"] = "bad"
    orphan["lead_id"] = "missing"
    raw["activities"] = pd.concat([raw["activities"], orphan.to_frame().T], ignore_index=True)
    t, r, a, m = clean(raw, D, C)
    assert m["L2"] == "L"
    assert len(t["leads"]) == 1
    assert len(r) == 1
    assert all(set(t[k].lead_id) == {"L"} for k in IDS)


def test_score_cap():
    t, *_ = clean(fixture(activities=10), D, C)
    assert route(t, D, C).iloc[0].score == 100


def test_run_twice(tmp_path):
    import shutil, sqlite3

    (tmp_path / "data/raw").mkdir(parents=True)
    for k, v in fixture(order=("2026-01-01", "2026-11-20"), ticket=("Open", "High")).items():
        v.to_csv(tmp_path / "data/raw" / f"{k}.csv", index=False)
    for folder in ["config", "sql"]:
        shutil.copytree(ROOT / folder, tmp_path / folder)
    a = run(tmp_path, str(D))
    b = run(tmp_path, str(D))
    pd.testing.assert_frame_equal(a, b)
    with sqlite3.connect(tmp_path / "output/crm.db") as db:
        assert db.execute("select count(*) from snapshots").fetchone()[0] == 1
    assert len(list((tmp_path / "output/team_queues").glob("*.csv"))) == 9
    assert len(list((tmp_path / "output/analytics").glob("*.csv"))) == 5
