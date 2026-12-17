import pytest
import pandas as pd
from src.pipeline import email, amount, clean, route
from test_quality import fixture, D, C

@pytest.mark.parametrize('value', ['a..b@example.com','.a@example.com','a.@example.com','a@-example.com','a@example-.com','a@ex_ample.com'])
def test_invalid_email(value):
    assert email(value) == ''

@pytest.mark.parametrize('value', ['1,2,3','1$2','$1,00','1e3','12.345','$$12','1 000'])
def test_invalid_currency(value):
    with pytest.raises(ValueError): amount(value)

@pytest.mark.parametrize('value,expected', [('$1,234.50',1234.5),('1234',1234),('0.01',.01)])
def test_valid_currency(value,expected):
    assert amount(value)==expected

def test_contactless_customer_retained():
    raw=fixture(order=('2026-01-01','2026-11-20'),ticket=('Open','High'))
    raw['leads'].loc[0,['email','phone']]=['bad','']
    tables,rejects,audit,_=clean(raw,D,C)
    row=route(tables,D,C).iloc[0]
    assert rejects.empty and row.team=='Service' and row.lifetime_value==100
    assert not row.outreach_allowed and 'recover contact' in row.reason

def test_stable_survivor_and_lineage():
    raw=fixture(activities=1)
    dup=raw['leads'].iloc[0].copy(); dup['lead_id']='Z'; dup['first_name']='Other'
    raw['leads']=pd.concat([dup.to_frame().T,raw['leads']],ignore_index=True)
    raw['activities'].loc[0,'lead_id']='Z'
    t,_,audit,m=clean(raw,D,C)
    assert m['Z']=='L' and t['activities'].iloc[0].lead_id=='L'
    assert audit.loc[audit.reason.str.startswith('merged into'),'source_row'].tolist()==[2]
    raw['leads']=raw['leads'].iloc[::-1]
    t2,_,_,m2=clean(raw,D,C)
    pd.testing.assert_frame_equal(t['leads'],t2['leads']); assert m==m2
