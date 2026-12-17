import argparse, json, re, sqlite3, hashlib, tempfile, shutil, os
from contextlib import closing
from pathlib import Path
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import pandas as pd
import yaml

ROOT=Path(__file__).resolve().parents[1]
IDS={'leads':'lead_id','activities':'activity_id','opportunities':'opp_id','orders':'order_id','tickets':'ticket_id'}
TEAMS=['Inside Sales','Enterprise Sales','Customer Success (Onboarding)','Service','Renewals','Win-back','Account Management','Marketing Nurture','Reactivation']
COUNTRIES={'in':'India','india':'India','us':'United States','usa':'United States','united states':'United States','uk':'United Kingdom','united kingdom':'United Kingdom','germany':'Germany','uae':'United Arab Emirates','united arab emirates':'United Arab Emirates'}

def parse_date(s):
    for fmt in ('%Y-%m-%d','%d/%m/%Y','%d-%b-%Y'):
        try: return datetime.strptime(s.strip(),fmt).date()
        except ValueError: pass
    raise ValueError('invalid date: '+s)

def email(s):
    s=s.strip().lower()
    return s if re.fullmatch(r'[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+',s) else ''

def amount(s):
    try: v=Decimal(s.replace('$','').replace(',','').strip())
    except InvalidOperation: raise ValueError('invalid amount')
    if not v.is_finite() or v<0: raise ValueError('invalid amount')
    return float(v)

def phone(s):
    n=re.sub(r'[^0-9]','',s)
    return ('+' if s.startswith('+') else '')+n if 7<=len(n)<=15 and not re.search(r'[A-Za-z]',s) else ''

def clean(raw, today, cfg):
    tables={}; audit=[]; rejects=[]; mapping={}
    def event(t,r,reason,kind):
        (rejects if kind=='reject' else audit).append(dict(table=t,record_id=r.get(IDS[t],''),reason=reason,raw=json.dumps(r,default=str),source_row=row_number))
    for t,idcol in IDS.items():
        out=[]; seen=set(); by_email={}
        for row_number, original in enumerate(raw[t].to_dict('records'), 2):
            r={k:str(v).strip() for k,v in original.items()}; key=r[idcol]
            try:
                if not key: raise ValueError('missing primary key')
                if key in seen: raise ValueError('duplicate primary key')
                if t=='leads':
                    r['created_date']=parse_date(r['created_date']).isoformat()
                    if r['created_date']>today.isoformat(): raise ValueError('future creation')
                    for field,fn in [('email',email),('phone',phone)]:
                        old=r[field]; r[field]=fn(old)
                        if not r[field]: event(t,original,'missing or invalid '+field,'audit')
                    if not (r['email'] or r['phone'] or (r['first_name'] and r['last_name'])): raise ValueError('no usable identity')
                    r['country']=COUNTRIES.get(r['country'].lower(),r['country'].title())
                    r['lead_status']=r['lead_status'].title()
                    if r['lead_status'] not in ['New','Working','Qualified','Converted','Lost','Disqualified']: raise ValueError('unknown lead status')
                    try:
                        size=int(r['company_size']); assert size>0
                    except (ValueError,AssertionError): size=None; event(t,original,'missing or invalid company size','audit')
                    r['company_size']=size
                    if r['email'] and r['email'] in by_email:
                        canonical=by_email[r['email']]; mapping[key]=canonical['lead_id']; seen.add(key)
                        for k,v in r.items():
                            if k!='lead_id' and canonical[k] in ('',None) and v not in ('',None): canonical[k]=v
                        conflicts=[k for k,v in r.items() if k not in ('lead_id','email') and v not in ('',None) and canonical[k] not in ('',None) and v!=canonical[k]]
                        if conflicts: event(t,original,'duplicate field conflicts: '+', '.join(conflicts),'audit')
                        canonical['created_date']=min(canonical['created_date'],r['created_date'])
                        if r['lead_status']=='Disqualified': canonical['lead_status']='Disqualified'
                        event(t,original,'merged into '+canonical['lead_id'],'audit'); continue
                    mapping[key]=key
                    if r['email']: by_email[r['email']]=r
                else:
                    if r['lead_id'] not in mapping: raise ValueError('orphan or rejected parent')
                    r['lead_id']=mapping[r['lead_id']]
                    if t=='activities':
                        r['activity_type']=r['activity_type'].lower()
                        if r['activity_type'] not in cfg['activity_weights']: raise ValueError('unknown activity type')
                        r['activity_date']=parse_date(r['activity_date']).isoformat()
                        if r['activity_date']>today.isoformat(): raise ValueError('future activity')
                    elif t=='opportunities':
                        r['stage']=r['stage'].title(); r['amount']=amount(r['amount']); r['close_date']=parse_date(r['close_date']).isoformat()
                        if r['stage'] not in ['Qualification','Proposal','Negotiation','Closed Won','Closed Lost']: raise ValueError('unknown opportunity stage')
                        if r['stage'].startswith('Closed') and r['close_date']>today.isoformat(): raise ValueError('future closed opportunity')
                    elif t=='orders':
                        r['amount']=amount(r['amount']); r['order_date']=parse_date(r['order_date']).isoformat(); r['contract_end_date']=parse_date(r['contract_end_date']).isoformat()
                        if r['order_date']>today.isoformat() or r['contract_end_date']<r['order_date']: raise ValueError('invalid order chronology')
                    else:
                        r['opened_date']=parse_date(r['opened_date']).isoformat(); r['status']=r['status'].title(); r['severity']=r['severity'].title()
                        if r['opened_date']>today.isoformat() or r['status'] not in ['Open','Pending','Escalated','Closed'] or r['severity'] not in ['Low','Medium','High']: raise ValueError('invalid ticket')
                seen.add(key); out.append(r)
            except ValueError as e: event(t,original,str(e),'reject')
        tables[t]=pd.DataFrame(out,columns=raw[t].columns)
    return tables,pd.DataFrame(rejects,columns=['table','record_id','reason','raw','source_row']),pd.DataFrame(audit,columns=['table','record_id','reason','raw','source_row']),mapping

def route(tables,today,c):
    result=[]
    for l in tables['leads'].to_dict('records'):
        a,o,p,t=[tables[k][tables[k].lead_id==l['lead_id']] for k in ['activities','orders','opportunities','tickets']]
        age=lambda s:(today-date.fromisoformat(s)).days
        score=min(c['score_cap'],sum(c['activity_weights'][r.activity_type] for r in a.itertuples() if 0<=age(r.activity_date)<=c['activity_window_days']))
        active=o[o.contract_end_date>=today.isoformat()]; end=min(active.contract_end_date) if len(active) else ''; days=-age(end) if end else None
        urgent=t[(t.status!='Closed') & ((t.severity=='High') | (t.status=='Escalated'))]
        sales='Enterprise Sales' if pd.notna(l['company_size']) and l['company_size']>=c['enterprise_min_employees'] else 'Inside Sales'
        if len(o):
            if len(urgent): stage,team,priority,reason='Service','Service','P1',f'{len(urgent)} urgent unresolved tickets'
            elif not len(active): stage,team,priority,reason='Win-back','Win-back','P2','All contracts expired'
            elif days<=c['renewal_days']: stage,team,priority,reason='Renewal','Renewals','P1' if days<=c['urgent_renewal_days'] else 'P2',f'Earliest active contract ends in {days} days'
            elif age(min(o.order_date))<=c['onboarding_days']: stage,team,priority,reason='Onboarding','Customer Success (Onboarding)','P2','Recent first order'
            else: stage,team,priority,reason='Active Customer','Account Management','P3','Active contract'
        elif l['lead_status']=='Disqualified': stage,team,priority,reason='Disqualified','Marketing Nurture','P3','Suppress outreach: disqualified'
        elif p.stage.isin(['Qualification','Proposal','Negotiation']).any(): stage,team,priority,reason='Opportunity',sales,'P1','Open opportunity'
        elif l['lead_status']=='Lost' or (p.stage=='Closed Lost').any(): stage,team,priority,reason='Lost','Reactivation','P3','Lost prospect'
        elif age(l['created_date'])>=c['dormant_days'] and (a.empty or age(max(a.activity_date))>=c['dormant_days']): stage,team,priority,reason='Dormant','Reactivation','P3','No recent activity'
        elif l['lead_status']=='Qualified' or score>=c['sql_threshold']: stage,team,priority,reason='SQL',sales,'P2','Qualified status or score threshold'
        elif score>=c['mql_threshold']: stage,team,priority,reason='MQL','Marketing Nurture','P3','Engagement threshold'
        else: stage,team,priority,reason='Subscriber','Marketing Nurture','P3','No higher rule matched'
        result.append(dict(**l,lifecycle_stage=stage,team=team,priority=priority,reason=reason+f'; score={score}'+('; company size unknown' if pd.isna(l['company_size']) else ''),score=score,lifetime_value=float(o.amount.sum()),renewal_days=days,in_renewal_window=days is not None and days<=c['renewal_days'],urgent_tickets=len(urgent),high_open_tickets=len(t[(t.severity=='High') & (t.status!='Closed')]),outreach_allowed=stage!='Disqualified'))
    return pd.DataFrame(result)

def _build(root=ROOT,reference=None):
    root=Path(root); c=yaml.safe_load((root/'config/rules.yaml').read_text()); today=parse_date(reference or str(c['reference_date'])); out=root/'output'; out.mkdir(exist_ok=True)
    raw={k:pd.read_csv(root/'data/raw'/f'{k}.csv',dtype=str,keep_default_na=False) for k in IDS}
    tables,rejects,audit,mapping=clean(raw,today,c); lifecycle=route(tables,today,c)
    lineage=[]
    rejected_rows={(r.table,r.source_row):r.reason for r in rejects.itertuples()}
    merged_rows={(r.table,r.source_row):r.reason for r in audit.itertuples() if r.reason.startswith('merged into ')}
    for k in IDS:
        for n,r in enumerate(raw[k].to_dict('records'),2):
            key=(k,n); rid=r[IDS[k]].strip(); parent=(rid if k=='leads' else r['lead_id'].strip())
            status='rejected' if key in rejected_rows else 'merged' if key in merged_rows else 'clean'
            lineage.append(dict(table=k,source_row=n,raw_record_id=rid,canonical_lead_id='' if status=='rejected' else mapping.get(parent,''),disposition=status,reason=rejected_rows.get(key,merged_rows.get(key,'accepted'))))
    lineage=pd.DataFrame(lineage)
    reconciliation={}
    for k in IDS:
        rejected=int((rejects.table==k).sum()); merged=int(((audit.table==k)&audit.reason.str.startswith('merged into ')).sum())
        reconciliation[k]={'raw':len(raw[k]),'clean':len(tables[k]),'rejected':rejected,'merged':merged}
        if len(raw[k])!=len(tables[k])+rejected+merged: raise RuntimeError(f'Row reconciliation failed: {k}')
    assert len(lifecycle)==len(tables['leads']) and lifecycle.lead_id.is_unique
    assert set(lifecycle.team)<=set(TEAMS)
    for k in IDS:
        if k!='leads': assert set(tables[k].lead_id)<=set(lifecycle.lead_id)
    input_version=hashlib.sha256(b''.join(hashlib.sha256((root/'data/raw'/f'{k}.csv').read_bytes()).digest() for k in IDS)).hexdigest()[:16]
    version=hashlib.sha256(json.dumps(c,sort_keys=True,default=str).encode()).hexdigest()[:12]
    with closing(sqlite3.connect(out/'crm.db')) as db, db:
        for k,v in {**tables,'lifecycle':lifecycle,'rejects':rejects,'audit':audit,'record_lineage':lineage,'lead_mapping':pd.DataFrame(list(mapping.items()),columns=['raw_lead_id','canonical_lead_id'])}.items(): v.to_sql(k,db,if_exists='replace',index=False)
        snap=lifecycle.assign(reference_date=today.isoformat(),rule_version=version,input_version=input_version)
        db.execute('CREATE TABLE IF NOT EXISTS snapshots AS SELECT *, CAST(NULL AS TEXT) reference_date, CAST(NULL AS TEXT) rule_version FROM lifecycle WHERE 0')
        if 'input_version' not in [r[1] for r in db.execute('PRAGMA table_info(snapshots)')]: db.execute('ALTER TABLE snapshots ADD COLUMN input_version TEXT')
        db.execute('DELETE FROM snapshots WHERE reference_date=? AND rule_version=? AND input_version=?',(today.isoformat(),version,input_version)); snap.to_sql('snapshots',db,if_exists='append',index=False)
        (out/'analytics').mkdir(exist_ok=True)
        for i,q in enumerate((root/'sql/analytics.sql').read_text().split(';'),1):
            if q.strip(): pd.read_sql_query(q,db).to_csv(out/'analytics'/f'query_{i}.csv',index=False)
    (out/'team_queues').mkdir(exist_ok=True); (root/'data/cleaned').mkdir(exist_ok=True)
    for k,v in tables.items(): v.to_csv(root/'data/cleaned'/f'{k}.csv',index=False)
    for team in TEAMS: lifecycle[lifecycle.team==team].sort_values(['priority','score','lead_id'],ascending=[True,False,True]).to_csv(out/'team_queues'/f'{re.sub(r"[^a-z0-9]+","_",team.lower()).strip("_")}.csv',index=False)
    for name,v in [('customer_lifecycle',lifecycle),('rejected_records',rejects),('data_quality_report',audit),('record_lineage',lineage)]: v.to_csv(out/f'{name}.csv',index=False)
    log={'reference_date':today.isoformat(),'rule_version':version,'input_version':input_version,'raw':{k:len(v) for k,v in raw.items()},'clean':{k:len(v) for k,v in tables.items()},'rejects':len(rejects),'audit_events':len(audit),'routed':len(lifecycle),'status':'success','reconciliation':reconciliation}
    (out/'pipeline.log').write_text(json.dumps(log,indent=2)); print(json.dumps(log,indent=2)); return lifecycle

def publish_files(files, backup):
    backup.mkdir(); previous=[]; changed=[]
    for i,(source,dest) in enumerate(files):
        saved=backup/str(i) if dest.exists() else None
        if saved is not None: shutil.copy2(dest,saved)
        previous.append((source,dest,saved))
    try:
        for source,dest,saved in previous:
            dest.parent.mkdir(parents=True,exist_ok=True)
            os.replace(source,dest); changed.append((dest,saved))
    except Exception:
        for dest,saved in reversed(changed):
            if saved is None: dest.unlink(missing_ok=True)
            else: os.replace(saved,dest)
        raise

def run(root=ROOT, reference=None):
    """Single-writer staged build; validate before replacing live database."""
    from src.verify import verify
    root=Path(root); out=root/'output'; out.mkdir(exist_ok=True)
    lock=out/'.pipeline.lock'
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    os.close(fd)
    try:
        with tempfile.TemporaryDirectory(prefix='.crm-stage-',dir=root) as temp:
            stage=Path(temp)
            for folder in ('config','sql','data/raw'):
                shutil.copytree(root/folder,stage/folder)
            (stage/'output').mkdir()
            if (out/'crm.db').exists():
                with closing(sqlite3.connect(out/'crm.db')) as source, closing(sqlite3.connect(stage/'output/crm.db')) as target:
                    source.backup(target)
            result=_build(stage,reference)
            if not verify(stage): raise RuntimeError('Quality gate failed; live database unchanged')
            # Roll back all replaced files on ordinary publication failures.
            # Readers must be stopped; this is not a crash-atomic multi-file transaction.
            files=[(f,root/base/f.relative_to(stage/base)) for base in ('output','data/cleaned') for f in (stage/base).rglob('*') if f.is_file()]
            publish_files(files,stage/'rollback')
            return result
    finally:
        lock.unlink(missing_ok=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--reference-date'); args=p.parse_args(); run(reference=args.reference_date)
