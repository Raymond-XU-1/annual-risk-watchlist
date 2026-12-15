"""Window construction. Retain incomplete windows as pending."""
from pathlib import Path
import csv,sys,tempfile,datetime as dt,hashlib,runpy,re,math
from bisect import bisect_right
import numpy as np
from functools import lru_cache
from archive import write,sha
root=Path(__file__).resolve().parents[1]
data=root/'inputs'
def read(f):
    with f.open(encoding='utf-8-sig',newline='') as h:return list(csv.DictReader(h))
@lru_cache(None)
def prices(f):
    a=read(f)
    q={x['date']:float(x['adjusted_close']) for x in a}
    assert len(a)==len(q) and min(q.values())>0 and list(q)==sorted(q)
    return q
def update(r,cal,s,m):
    if r['end_short']:
        j=bisect_right(cal,r['filed'])
        days=cal[j-1:j+21]
        assert days[-1]==r['end_short'] and days[0]<=r['filed']<days[1]
        for prefix,label,series in [('f','stock21',s),('m','spy21',m)]:
            u=np.diff(np.log([series[d] for d in days]))
            r[label]=np.std(u,ddof=1)*math.sqrt(252)
            r[prefix+'_end5']=np.std(u[-5:],ddof=1)*math.sqrt(252)
            r[prefix+'_post_return']=sum(u)
def get(project,out):
    post=project/'post_presentation'
    old=post/'fy2026_validation'
    sys.path.insert(0,str(old/'src'))
    import panel as fp,models as fm
    with tempfile.TemporaryDirectory() as s:
        h,c=fp.load(project,Path(s))
        ck=fm.frozen(h,c,Path(s),project)
    from tableio import typed
    grid=typed(post/'decision_study/data/grid.csv')
    vv={dt.datetime.strptime(q['DATE'],'%m/%d/%Y').date().isoformat():float(q['CLOSE']) for q in read(post/'volatility_review/local_inputs/VIX_History.csv')}
    src=project/'research/local_inputs';later=old/'inputs/prices'
    first=prices(src/'SPY.csv');last=prices(later/'SPY.csv')
    cal=sorted(set(first)|set(last))
    assert max(cal)=='2026-12-11'
    for z in c:
        stock=later/z['source']
        if not stock.exists():stock=src/z['source']
        update(z,cal,prices(stock),last if max(prices(stock))>max(first) else first)
    elig=read(data/'eligibility.csv')
    syms=sorted({r['ticker'] for r in elig})
    assert len(syms)==36 and len(h)==119 and len(grid)==1764
    assert not set(syms).intersection(r['ticker'] for r in grid+h+c)
    ext=[];ct=[];audit=[]
    dayset=['2026-06-01','2026-09-02']
    for r in elig+[dict(case=t+'#'+d,ticker=t,filed=d,industry='control',status='control') for t in syms for d in dayset]:
        t=r['ticker'];s=prices(data/'prices'/(t+'.csv'))
        m=first if r['filed']<'2026-02-01' else last
        if max(m)<min(cal[bisect_right(cal,r['filed'])+62:]+[max(cal)]):raise ValueError(r['case'])
        z=dict(r,old=False,fallback=0)
        z.update(fp.market(z,cal,s,m))
        z['vix']=vv[z['last_pre']]
        update(z,cal,s,m)
        (ct if r['status']=='control' else ext).append(z)
        audit.append({key:z[key] for key in ['case','filed','last_pre','start_short','end_short','start_long','end_main','n_sessions','status']}|dict(spy_vintage=max(m)))
    assert max(z['end_main'] for z in grid+h)<min(z['start_short'] for z in ct)
    assert max(z['end_main'] for z in ct if z['filed']==dayset[0])<min(z['start_short'] for z in ct if z['filed']==dayset[1])
    write(out/'dates.csv',audit)
    for r in grid+h+c+ext+ct:
        r['vix']=vv[r['last_pre']]
        if r.get('fallback'):continue
        r['price']=r['fwin126']-r['mwin126']-r['fv63']+r['mv63']
        for stop in ('end_short','end_main'):
            if r[stop]:assert r[stop]>r['filed']>r['last_pre']
        if r['end_main']:assert r['end_short']<r['start_long']<r['end_main']
    def txt(rows):
        return {z['case']:np.array([float(z[k]) if k not in ('assertions','conditional_link') else math.log1p(float(z[k])) for k in ('ratio','new_words','assertions','conditional_link','density')]) for z in rows}
    features=txt(read(post/'evidence_lab/inputs/features.csv'))|txt(read(data/'text.csv'))
    sys.path.insert(0,str(post/'djia30_review/IEDA4000H_Experiments/src'))
    from disclosures import compare
    for g in read(old/'inputs/sources.csv'):
        q,_=compare((project/g['prior_file']).read_text(encoding='utf-8-sig'),(old/g['new_file']).read_text())
        features.update(txt([dict(q,case=g['ticker']+'@'+g['current_filed'])]))
    for r in h+c+ext:
        if r['case'] in features:r['text']=features[r['case']]
    flags={i['case']:i for i in read(data/'screens.csv')}
    for r in ext:
        if r['case'] in flags:
            z=flags[r['case']]
            r.update({k:int(z[k]) for k in fp.KEYS});r['label']=z['decision']
    assert len(flags)==len([z for z in ext if z['status']=='verified pair' and z['filed']>='2026'])
    return h,[z for z in c if z['issuer_fy']==2026],ext,ct,grid,ck

