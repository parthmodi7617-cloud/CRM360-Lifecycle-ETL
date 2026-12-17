from datetime import timedelta
from src.pipeline import clean, route
from test_quality import fixture, D, C


def test_phone_only_contact_is_retained():
    raw = fixture()
    raw['leads'].loc[0, 'email'] = 'invalid'
    tables, rejects, *_ = clean(raw, D, C)
    assert len(tables['leads']) == 1 and rejects.empty
    assert tables['leads'].iloc[0].email == ''


def test_renewal_boundary_and_service_precedence():
    for days, expected in [(0, 'Renewal'), (30, 'Renewal'), (31, 'Active Customer')]:
        raw = fixture(order=('2026-01-01', str(D + timedelta(days=days))))
        tables, *_ = clean(raw, D, C)
        assert route(tables, D, C).iloc[0].lifecycle_stage == expected
    raw = fixture(order=('2026-01-01', str(D)), ticket=('Open', 'High'))
    tables, *_ = clean(raw, D, C)
    row = route(tables, D, C).iloc[0]
    assert row.team == 'Service' and row.in_renewal_window
