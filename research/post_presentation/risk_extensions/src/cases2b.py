"""Assemble and audit the four study cohorts from fixed snapshots."""
import sys, csv, json, re, runpy, tempfile
import datetime as dt
from pathlib import Path
from collections import defaultdict
from hashlib import sha256
from bisect import bisect_left, bisect_right
import numpy as np
from sections import read, write, sha
here = Path(__file__).resolve().parents[1]
inputs = here/'inputs'
drivers = 'policy legal operations commercial macro technology'.split()
def check_manifest(root, file):
    for line in (root/file).read_text().splitlines():
        digest, path = line.split(None, 1)
        assert sha((root/path).read_bytes()) == digest, path

def more_cases(p, cal, spy, out):
    import panel, market
    terms = runpy.run_path(str(p/'batch/results/agent_evidence_20261123/experiment.py'))['TERMS']
    changes = {r['case']:r for r in read(inputs/'changes.csv')}
    docs = {r['id']:r for r in read(inputs/'source_audit.csv')}
    reg = {r['ticker']:r for r in read(market.data/'next_edgar.csv') if r['filed'] >= '2026-06'}
    vix = {dt.datetime.strptime(z['DATE'],'%m/%d/%Y').date().isoformat():float(z['CLOSE'])
           for z in read(p/'post_presentation/volatility_review/local_inputs/VIX_History.csv')}
    added = []
    assert len(docs)==54 and len(changes)==len(reg)==27
    for z in read(inputs/'offcycle.csv'):
        t=z['ticker']
        a,b = [docs[t+'-'+s] for s in 'ab']
        assert a['period'] < b['period'] and a['filed'] < b['filed']
        assert all(b[k]==reg[t][k] for k in ('accession','filed','url'))
        assert all(int(x['words'])>1000 and x['replacement']=='0' for x in (a,b))
        assert z['case']==t+'@'+b['filed']
        assert all(0 < len(z[k].split())<=21 for k in ('earlier_anchor','later_anchor'))
        r=dict(case=z['case'],ticker=t,filed=b['filed'],fallback=0,label=z['label'],
               yes=int(z['label']=='yes'),unresolved=int(z['label']=='review'))
        s=market.prices(market.data/'new_prices'/(t+'.csv'))
        r.update(panel.market(r,cal,s,spy))
        market.update(r,cal,s,spy)
        r['vix']=vix[r['last_pre']]
        r['price']=r['fwin126']-r['mwin126']-r['fv63']+r['mv63']
        q=changes[r['case']]
        r['text']=np.array([float(q['ratio']),float(q['new_words']),np.log1p(float(q['assertions'])),np.log1p(float(q['conditional_link'])),float(q['density'])])
        # Old vocabulary comparator uses only the retained later anchor.
        s=z['later_anchor'] if r['yes'] else ''
        r['fin']=int(bool(terms.search(s)))
        r['amount']=int(bool(re.search(r'[$€£]\s*\d|\d+(\.\d+)?\s*(million|billion|thousand|%)',s,re.I)))
        r['adverse']=int(bool(re.search(r'\b(loss(es)?|costs?|declin\w*|lower|decreas\w+|harm\w*|advers\w*|reduc\w*|negativ\w*|expens\w*|impair\w*|penalt\w*|charg\w*)\b',s,re.I)))
        added.append(r)
    return added

def flag_cases(p, cases, out):
    post=p/'post_presentation'
    table={r['case']:r['review_folder'] for r in read(p/'batch/results/programme_cases.csv')}
    tr={r['case']:r for r in read(post/'forecast_transfer/inputs/screens.csv')}
    other={r['case']:r for r in read(inputs/'offcycle.csv')}
    codes=defaultdict(list)
    for x in read(inputs/'legacy_coding.csv'):codes[x['case']].append(x)
    assert len(codes)==66 and sum(map(len,codes.values()))==79
    used=set()
    summary=[]
    for r in cases:
        t=r['ticker']; k=r['case']
        if k in other:
            group=[other[k]] if r['yes'] else []
        else:
            if k in tr: quotes=[tr[k]] if tr[k]['decision']=='yes' else []
            else:
                path=p/table[k] if k in table else post/'fy2026_validation/inputs/readings'/t
                quotes=[z for z in read(path/'candidates.csv') if z['decision']=='yes']
            group=codes.get(k,[])
            for j,(z,c) in enumerate(zip(quotes,group,strict=True),1):
                assert c['event']==str(j)
                assert all(sha(z[a+'_anchor'].encode())==c[b+'_sha256'] for a,b in [('earlier','prior'),('later','later')]),k
                used.add(k)
        assert bool(r['yes'])==bool(group)==(r['label']=='yes') and bool(r['unresolved'])==(r['label']=='review'),k
        assert all(x['driver'] in drivers and int(x['stage']) in (1,2,3) for x in group)
        for name, sel in [('full',group),('strict',[x for x in group if x['weak']=='0'])]:
            severity=[max([int(x['stage']) for x in sel if x['driver']==c],default=0) for c in drivers]
            money=int(any(int(x['amount']) for x in sel))
            r[name]=[max(severity), money]+severity
        assert len(r['text'])==5
        summary.append(dict(cohort=r['cohort'],case=k,ticker=t,filed=r['filed'],label=r['label'],
            n_positive=len(group),stage=r['full'][0],cash_amount=r['full'][1],strict_stage=r['strict'][0],
            weak=sum(int(x['weak']) for x in group),**dict(zip(drivers,r['full'][2:])),last_pre=r['last_pre'],
            first_day=r['start_short'],day21=r['end_short'],day22=r['start_long'],day63=r['end_main'],sessions=min(r['n_sessions'],63)))
    assert used==set(codes)
    write(out/'filings.csv',summary)

def series_for(p,r):
    import market
    g=r['cohort'];base=p/'research/local_inputs';later=p/'post_presentation/fy2026_validation/inputs/prices'
    if g in ('Feb','Offcycle'):
        path=market.data/('prices' if g=='Feb' else 'new_prices')/(r['ticker']+'.csv')
    else:
        path=base/r['source']
        if g=='FY26' and (later/r['source']).exists():path=later/r['source']
    s=market.prices(path)
    old=market.prices(base/'SPY.csv')
    m=market.prices(later/'SPY.csv') if g in ('Feb','Offcycle') or max(s)>max(old) else old
    return s,m

def returns(p,cal,r):
    s,m=series_for(p,r)
    a=bisect_left(cal,r['filed']);b=bisect_right(cal,r['filed'])
    pre=cal[a-127:a]; post=cal[b-1:b+63]
    assert pre[-1]==r['last_pre']<r['filed']<post[1] and len(pre)==127
    r.update(start_short=post[1],n_sessions=len(post)-1)
    for i,key in [(21,'end_short'),(22,'start_long'),(63,'end_main')]:
        assert (post[i] if i<len(post) else '')==r[key],(r['case'],i)
    def ret(dates):
        return np.diff(np.log([[z[x] for x in dates] for z in (s,m)]),axis=1)
    if len(post)>=22:
        j=b+20
        r['at21']=ret(cal[j-63:j+1])
        assert cal[j]==r['end_short'] and r['at21'].shape==(2,63)
    return ret(pre),ret(post)

def load(p,out):
    check_manifest(here,'inputs/design.sha256');check_manifest(here,'inputs/lock.sha256')
    transfer=p/'post_presentation/forecast_transfer'
    check_manifest(transfer,'inputs/data.sha256')
    sys.path.insert(0,str(transfer/'src'))
    import market
    with tempfile.TemporaryDirectory() as d:
        h,fy,ext,_,grid,ck=market.get(p,Path(d))
    first=market.prices(p/'research/local_inputs/SPY.csv')
    last=market.prices(p/'post_presentation/fy2026_validation/inputs/prices/SPY.csv')
    cal=sorted(set(first)|set(last))
    feb=[r for r in ext if 'yes' in r]
    more=more_cases(p,cal,last,out)
    assert [len(h),len(fy),len(feb),len(more)]==[119,10,30,27]
    assert len({z['ticker'] for z in h+fy+feb+more})==87
    for name,rows in [('Dow',h),('FY26',fy),('Feb',feb),('Offcycle',more),('Grid',grid)]:
        for r in rows:
            r['cohort']=name
            r['score']=name not in ('Dow','Grid') or (name=='Dow' and r['filed']>='2025-01-01')
            r['pre'],r['post']=returns(p,cal,r)
    cases=h+fy+feb+more
    assert len({r['case'] for r in cases})==186
    flag_cases(p,cases,out)
    return cases,grid
