"""Keep all three readings. Agreement measures consistency, never truth."""
from pathlib import Path
import json,sys,subprocess,collections,itertools
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from ledger import E,F,P,HERE,rows,write,digest
R=HERE/'review'
NAMES=('original','prior','local')
# Free-text comments are explanatory only. Keep them outside the source.
def reading_notes():
    import os
    path=os.environ.get('WATCHLIST_ANNOTATIONS')
    if path and (Path(path)/'reading_notes.json').is_file():
        return json.loads((Path(path)/'reading_notes.json').read_text())
    local=D/'output/readings.csv'
    return {r['ticker']:r['reading_note'] for r in rows(local)} if local.is_file() else {}
def index(f,col='ticker'):
    ls=rows(f);d={x[col]:x for x in ls}
    assert len(d)==len(ls)
    return d
def compare(out):
    from cases2b import drivers
    subprocess.run([sys.executable,'-B',str(F/'src/second_reader.py'),out/'first_month','--project',P],check=True)
    q0=index(R/'comparison/fiscal_check/agreement.csv')
    q1=index(out/'first_month/agreement.csv')
    meta=index(F/'output/eligibility.csv')
    orig={x['ticker']:x for x in rows(E/'output/filings.csv') if x['cohort']=='FY26'}
    prior=index(R/'readings/answers.csv');events=rows(R/'readings/passages.csv')
    cache=index(R/'comparison/comparison.csv')
    current=index(D/'labels.csv');mapping=index(F/'blind_review/manifest.csv')
    assert set(q0)==set(q1)==set(meta)==set(current)==set(mapping) and set(orig)==set(current)-{'HD'}
    notes=reading_notes()
    items={};record=[];records=[]
    for t,local in current.items():
        v=meta[t];k=v['case'];s=prior[t]
        assert local['case']==s['case']==k and (v['issuer_fy']=='2026')==(t!='HD')
        assert mapping[t]['earlier_hash']==s['source_a'] and mapping[t]['later_hash']==s['source_b']
        assert t=='HD' or (orig[t]['case']==k and orig[t]['label']==v['label'])
        c=orig.get(t,{})
        e=[x for x in events if x['case']==k and x['decision']=='yes']
        a=(v['label'],int(c.get('stage',0)),int(c.get('cash_amount',0)),tuple(sorted(d for d in drivers if int(c.get(d,0))>0)))
        b=(s['decision'],int(s['stage']),int(any(x['currency']=='1' for x in e)),tuple(sorted(set(x['driver'] for x in e))))
        z=(local['filing_decision'],int(local['stage']),int(local['amount']),tuple(sorted(filter(None,local['drivers'].split(',')))))
        assert q0[t]['first']==q1[t]['first']==a[0] and q0[t]['other']==b[0] and q1[t]['other']==z[0]
        assert q1[t]['first_prediction']==q0[t]['first_prediction']
        assert (a[0],b[0])==(cache[t]['original'],cache[t]['second'])
        row=dict(batch=local['batch'],ticker=t,issuer_fy=v['issuer_fy'],case=k)
        for name,p in zip(NAMES,(a,b,z)):
            assert (p[0]=='yes')==(p[1]>0)==bool(p[3]) and p[2]<=int(p[0]=='yes')
            row[name]=p[0];row[name+'_stage']=p[1];row[name+'_amount']=p[2];row[name+'_driver']=','.join(p[3])
        row.update(unanimous=int(a[0]==b[0]==z[0]),strict=int(a==b==z),short=int(t!='HD' and bool(v['end_short'])),later=int(t!='HD' and bool(v['end_main'])),
            anchors=int(local['exact_anchors']),checker=local['result'],metric=local['metric'],limit=local['unresolved'],reading_note=notes.get(t,''))
        items[t]=row;record.append(row)
    write(out/'readings.csv',record)
    counts=[]
    for panel,g in [('packet',record),('FY26',[x for x in record if x['ticker']!='HD'])]:
        for u,v in itertools.combinations(NAMES,2):
            m=collections.Counter((x[u],x[v]) for x in g)
            labels=['yes','no','review']
            n=len(g);agree=sum(m[l,l] for l in labels)
            expected=sum(sum(x[u]==l for x in g)*sum(x[v]==l for x in g) for l in labels)
            joint=[x for x in g if x[u]==x[v]=='yes']
            stats={col+'_matches':sum(x[u+'_'+col]==x[v+'_'+col] for x in joint) for col in ('stage','amount','driver')}
            records.append(dict(panel=panel,left=u,right=v,n=n,matches=agree,agreement=agree/n,kappa=(agree*n-expected)/(n*n-expected),joint_yes=len(joint),**stats))
            for l in labels:counts.append(dict(panel=panel,left=u,right=v,decision=l,**{r:m[l,r] for r in labels}))
    write(out/'agreement.csv',records);write(out/'matrices.csv',counts)
    return items,q0,q1,records

