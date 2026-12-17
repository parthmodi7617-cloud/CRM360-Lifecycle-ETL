from test_quality import fixture, D, C
from src.pipeline import clean, route


def test_lead_without_contact_method_is_rejected():
    raw = fixture()
    raw["leads"].loc[0, ["email", "phone"]] = ["bad", ""]
    tables, rejects, *_ = clean(raw, D, C)
    assert tables["leads"].empty
    assert rejects.reason.tolist() == ["no contact method"]


def test_opportunity_priority_follows_stage():
    for stage, priority in [("Qualification", "P2"), ("Proposal", "P1"), ("Negotiation", "P1")]:
        tables, *_ = clean(fixture(opp=stage), D, C)
        assert route(tables, D, C).iloc[0].priority == priority
