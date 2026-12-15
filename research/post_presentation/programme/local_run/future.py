"""Separate Dec 13 sensitivity record. No modification to official forecast ledgers."""
from rescore import *
from ledger import CUT, dates
import argparse
BOOK=D/'future_cases.csv';LOCK=D/'future.sha256'
def predictions():
    p=E/'output/pending.csv'
    assert digest(p)==(p.parent/'pending.sha256').read_text().split()[0]
    info=index(D/'output/readings.csv')
    calendar={(x['ticker'],x['window']):x for x in rows(HERE/'windows/calendar.csv')}
    prior=index(R/'comparison/fiscal_check/agreement.csv')
    local=index(D/'output/first_month/agreement.csv')
    with tempfile.TemporaryDirectory() as tmp:cases,grid=base.load(P,Path(tmp))
    for r in cases+grid:engine.build_targets(r)
    idx={x['case']:i for i,x in enumerate(cases)}
    X=engine.feature_sets(cases)['combined']
    matrices=[X.copy() for a in NAMES]
    for t in ('DIS','AAPL','V'):
        q=info[t];i=idx[q['case']]
        for x,name in zip(matrices,NAMES):
            value=[int(q[name]=='review'),int(q[name+'_stage'])/3,int(q[name+'_amount'])]+[int(k in q[name+'_driver'].split(',')) for k in base.drivers]
            if name=='original':assert np.allclose(X[i],value)
            x[i]=value
    out=[]
    pending=[x for x in rows(p) if x['cohort']=='FY26']
    assert len(pending)==43
    for task,h in sorted({(v['task'],v['window']) for v in pending}):
        binary=task.startswith('spike')
        f=engine.predict_prices(grid,cases,task,h)
        anchors={n:np.array([a[k] if a else np.nan for a in f]) for k,n in [(1,'price'),(2,'mix')]}
        if h=='refresh' and not binary:
            anchors['rolling']=np.array([.5*(engine.metric(*r['at21'],task,r['measure'][task]['beta'])+r['measure'][task]['first']) if r['end_short'] else np.nan for r in cases])
        y=np.array([engine.truth(r,task,h) for r in cases],float)
        for v in pending:
            if (v['task'],v['window'])!=(task,h):continue
            i=idx[v['case']];t=v['ticker'];q=info[t];origin=v['origin']
            assert not v['actual'] and not v['end'] and np.isnan(y[i]) and v['grid_last']<origin<=CUT
            assert t!='DIS' or h!='refresh'
            end='end_short' if h=='first' else 'end_main'
            train=[j for j,c in enumerate(cases) if c['cohort']=='Dow' and c[end] and c[end]<origin]
            assert i not in train and len(train)==int(v['prior_filings']) and np.isfinite(y[train]).all()
            cal=calendar[t,'1–21' if h=='first' else '22–63']
            start=list(dates(v['filed'],'2027-03-31'))[1 if h=='first' else 22]
            assert start>origin and (not v['start'] or start==v['start'])
            elapsed=max(0,int(cal['sessions'])-(0 if h=='first' else 21))
            assert cal['scheduled_close']>CUT and cal['remaining']==v['remaining']
            for name,w in anchors.items():
                if task=='relative' and name!='price':continue
                if name!='rolling':close(w[i],v[name])
                def fit(x):
                    a=engine.overlay(x,train,i,w,y,binary,80,False)
                    return a if binary else max(.001,a)
                if task=='relative':
                    values=[float(v['legacy_calm']),float(prior[t]['second_prediction']),float(local[t]['second_prediction'])]
                    close(values[0],local[t]['first_prediction'])
                else:
                    values=[fit(x) for x in matrices]
                    if name!='rolling':close(values[0],v['combined' if name=='price' else 'mix_plus'])
                assert all(math.isfinite(x) and (not binary or 0<x<1) for x in values)
                mean=sum(values)/3
                out.append(dict(recorded='2026-12-13',price_cut=CUT,case=v['case'],task=task,window=h,anchor=name,model_asof=origin,
                    start=start,elapsed_target_sessions=elapsed,due=cal['scheduled_close'],reference=w[i],**dict(zip(NAMES,values)),
                    mean=mean,unanimous=mean if int(q['unanimous']) else w[i],strict=mean if int(q['strict']) else w[i]))
    assert len(out)==93 and len({(x['case'],x['due']) for x in out})==4
    return out
def verify():
    assert digest(BOOK)==LOCK.read_text().split()[0]
def grade(folder,destination):
    verify()
    if destination.exists():raise FileExistsError(destination)
    asof=json.loads((folder/'summary.json').read_text())['as_of']
    registered={(r['case'],r['task'],r['window']):r for r in rows(folder/'extensions.csv') if r['model']=='price'}
    check={(r['case'],r['task'],r['window']):r for r in rows(E/'output/pending.csv') if r['cohort']=='FY26'}
    result=[]
    for r in rows(BOOK):
        key=(r['case'],r['task'],r['window']);v=registered[key]
        assert r['model_asof']==v['origin'] and v['as_of']==asof
        close(check[key]['price'],v['forecast'])
        known=bool(v['actual'])
        assert known==(asof>=r['due']) and (not known or v['end']==r['due'])
        for m in ('reference',*METHODS):
            result.append(dict(case=r['case'],task=r['task'],window=r['window'],anchor=r['anchor'],method=m,as_of=asof,due=r['due'],
                elapsed_at_lock=r['elapsed_target_sessions'],forecast=r[m],actual=v['actual'],loss=loss(r['task'],float(r[m]),float(v['actual'])) if known else '',status='scored' if known else 'pending'))
    assert len(result)==651
    write(destination,result)
    print('Sensitivity only.',sum(x['status']=='scored' for x in result),'of',len(result),'method rows have full outcomes.')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Enable assertions')
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--create',action='store_true');group.add_argument('--grade',nargs=2,type=Path)
    opt=parser.parse_args()
    if opt.grade:grade(*opt.grade)
    elif opt.create:
        assert not BOOK.exists() and not LOCK.exists()
        write(BOOK,predictions())
        LOCK.write_text(digest(BOOK)+'  '+BOOK.name+'\n')
    else:
        verify()
        from replay import compare
        with tempfile.TemporaryDirectory() as z:
            f=Path(z)/BOOK.name;write(f,predictions());compare(f,BOOK)
            grade(HERE/'windows',Path(z)/'out.csv')
        print('PASS 93 baseline-target-date rows, four open issuer windows. Nothing added to approved scores.')

