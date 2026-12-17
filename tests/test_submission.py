import json, sqlite3
from contextlib import closing
import pandas as pd
import pytest
from src.pipeline import clean, route, run, amount
from test_quality import fixture, D, C
from test_release import setup


def test_future_and_duplicate_activity():
    raw = fixture(activities=1)
    a = raw['activities'].iloc[0].copy()
    future = a.copy(); future['activity_id']='future'; future['activity_date']='2026-11-17'
    raw['activities'] = pd.concat([raw['activities'], a.to_frame().T, future.to_frame().T], ignore_index=True)
    t, rejects, _, _ = clean(raw,D,C)
    assert len(t['activities']) == 1
    assert set(rejects.reason) == {'duplicate primary key','future activity'}
    assert route(t,D,C).iloc[0].score == 25


def test_activity_window_boundary():
    raw = fixture(created='2026-01-01', activities=3)
    raw['activities']['activity_date']='2026-08-18'
    t,*_=clean(raw,D,C)
    assert route(t,D,C).iloc[0].lifecycle_stage == 'SQL'


def test_missing_source_owner():
    raw=fixture(); raw['leads']['source']=''; raw['leads']['owner']=''
    t,_,audit,_=clean(raw,D,C)
    assert t['leads'].iloc[0].source=='Unknown'
    assert audit.reason.str.contains('missing owner').any()


def test_amount_overflow():
    with pytest.raises(ValueError): amount('1e999')


def test_repeat_all_tables_and_exports(tmp_path):
    setup(tmp_path)
    def state():
        with closing(sqlite3.connect(tmp_path/'output/crm.db')) as db:
            names=[r[0] for r in db.execute("select name from sqlite_master where type='table'")]
            tables={n:db.execute(f'SELECT * FROM "{n}" ORDER BY rowid').fetchall() for n in names}
        files={str(p.relative_to(tmp_path)):p.read_bytes() for base in ('output','data/cleaned') for p in (tmp_path/base).rglob('*.csv')}
        return tables,files
    run(tmp_path,str(D)); before=state(); run(tmp_path,str(D)); assert state()==before
    log=json.loads((tmp_path/'output/pipeline.log').read_text())
    assert set(log['stages'])=={'extract','clean_dedupe_reject','score_route','load','verify'}


def test_missing_schema_preserves_release(tmp_path):
    setup(tmp_path); run(tmp_path,str(D)); db=tmp_path/'output/crm.db'; before=db.read_bytes()
    p=tmp_path/'data/raw/leads.csv'; pd.read_csv(p).drop(columns='email').to_csv(p,index=False)
    with pytest.raises(ValueError,match='missing columns'): run(tmp_path,str(D))
    assert db.read_bytes()==before


def test_rule_change_keeps_previous_snapshot(tmp_path):
    setup(tmp_path); run(tmp_path,str(D))
    p=tmp_path/'config/rules.yaml'; p.write_text(p.read_text().replace('sql_threshold: 60','sql_threshold: 70'))
    run(tmp_path,str(D))
    with closing(sqlite3.connect(tmp_path/'output/crm.db')) as db:
        assert db.execute('select count(distinct rule_version) from snapshots').fetchone()[0]==2
