"""Reproduce the supplemental weight experiment from saved forecasts and votes.
Run with standard Python 3.11+. The included extracts contain no market tape.
"""
from pathlib import Path
from statistics import median, mean
from math import isclose, isfinite
import argparse, csv
D = Path(__file__).resolve().parent
REPS = [('rolling', 'old_rolling_events'), ('published_price', 'old_events'), ('vix_model', 'events')]
NAMES = ['rolling','regression','market','median']
METHODS = ['price','full','agreement','half','cap','trained','trained_agreement']
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def write(name, a):
    with (D/name).open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,a[0].keys(),lineterminator='\n')
        w.writeheader()
        w.writerows(a)
def refresh():
    h=D.parents[1]/'post_presentation/programme'
    v=[x for x in read(h/'consensus/results/votes.csv') if x['sample']=='External']
    q={x['case']:x for x in v}
    source=read(h/'replication/results/predictions.csv')
    keys=['case','ticker','cohort','task','filed','asof','start','end','actual']+[k for z in REPS for k in z]
    t=[]
    for x in source:
        if x['origin']!='refresh' or x['cohort'] not in ['Feb','Offcycle','Dow']: continue
        z={k:x[k] for k in keys}
        if x['cohort']=='Dow':
            assert x['case'] not in q
            z['unanimous']=''
        else:
            r=q[x['case']]
            assert x['decision']==r['lead']
            assert int(r['unanimous'])==int(r['lead']==r['alpha']==r['beta'])
            z['unanimous']=r['unanimous']
        t.append(z)
    assert len(t)==208 and len(q)==55
    write('inputs.csv', t)

def estimates(row,j):
    b,a=map(list,zip(*[(float(row[k]),float(row[m])) for k,m in REPS]))
    b.append(median(b))
    a.append(median(a))
    return b[j],a[j],float(row['actual'])

def weight(examples):
    points=sorted(((y-b)/(a-b),abs(a-b)) for b,a,y in examples if abs(a-b)>1e-14)
    mass=sum(s for _,s in points)
    current=0.
    w=0.
    for t,s in points:
        current+=s
        if current*2>=mass:
            w=max(0.,min(1.,t))
            break
    def loss(k):
        return sum(abs(y-(b+k*(a-b))) for b,a,y in examples)
    best=min(loss(k) for k in [0.,1.]+[t for t,_ in points if 0<t<1])
    assert abs(loss(w)-best)<1e-10
    return w

def run():
    data=read(D/'inputs.csv')
    cases=[]; summary=[]; parts=[]
    for target in ['down','total']:
        test=[z for z in data if z['task']==target and z['cohort']!='Dow']
        history=[z for z in data if z['task']==target and z['cohort']=='Dow']
        assert len(history)==49 and len(test)==len(set(z['ticker'] for z in test))==55
        assert not {z['ticker'] for z in test}&{z['ticker'] for z in history}
        for j,name in enumerate(NAMES):
            out=[]
            for x in test:
                train=[z for z in history if z['end']<x['asof']]
                assert len(train)>=15 and x['filed']<x['asof']<x['start']<x['end']
                w=weight([estimates(z,j) for z in train])
                b,a,y=estimates(x,j)
                g=int(x['unanimous'])
                delta=a-b
                capped=max(-.1*b,min(.1*b,delta))
                estimates_map=dict(price=b,full=a,agreement=b+delta*g,half=.5*(a+b),
                                   cap=b+g*capped,trained=b+w*delta,trained_agreement=b+w*delta*g)
                assert all(isfinite(v) and v>0 for v in estimates_map.values())
                kind='split'
                if g:
                    if abs(delta)<1e-12: kind='unchanged'
                    elif delta*(y-b)<=0:kind='wrong_way'
                    elif abs(delta)>abs(y-b):kind='past_target'
                    else:kind='toward'
                z=dict(case=x['case'],target=target,method=name,cohort=x['cohort'],asof=x['asof'],
                       latest=max(z['end'] for z in train),ntrain=len(train),w=w,actual=y,group=kind,
                       gain_pp=100*(abs(b-y)-abs(estimates_map['agreement']-y)),**estimates_map)
                out.append(z)
            cases.extend(out)
            for cohort in ['All','Feb','Offcycle']:
                keep=[z for z in out if cohort=='All' or z['cohort']==cohort]
                mae={k:100*mean(abs(z[k]-z['actual']) for z in keep) for k in METHODS}
                gains={k+'_pct':100*(1-mae[k]/mae['price']) for k in METHODS[1:]}
                summary.append(dict(target=target,method=name,cohort=cohort,n=len(keep),
                    n_min=min(z['ntrain'] for z in keep),n_max=max(z['ntrain'] for z in keep),
                    w_min=min(z['w'] for z in keep),w_max=max(z['w'] for z in keep),**mae,**gains))
                detail=[]
                for k in ['split','unchanged','wrong_way','past_target','toward']:
                    v=[z for z in keep if z['group']==k]
                    detail.append(dict(target=target,method=name,cohort=cohort,group=k,n=len(v),
                             better=sum(z['gain_pp']>1e-10 for z in v),
                             worse=sum(z['gain_pp']< -1e-10 for z in v),
                             contribution_pp=sum(z['gain_pp'] for z in v)/len(keep)))
                assert abs(sum(z['contribution_pp'] for z in detail)-mae['price']+mae['agreement'])<1e-10
                parts.extend(detail)
    assert len(cases)==440 and len(summary)==24
    return {'losses.csv':summary,'decomposition.csv':parts,'predictions.csv':cases}
def check(name,rows):
    saved=read(D/name)
    assert len(saved)==len(rows)
    for r,s in zip(rows,saved):
        assert r.keys()==s.keys()
        for k,v in r.items():
            assert (v==s[k] if type(v)==str else isclose(v,float(s[k]),rel_tol=1e-9,abs_tol=1e-10)), (k,v,s[k])
if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--refresh',action='store_true',help='Re-extract from the original full private project')
    options=arg.parse_args()
    if options.refresh: refresh()
    for file,results in run().items():
        if options.refresh:write(file,results)
        check(file,results)
    print('PASS 440 paired rows, all breakpoints, 24 group summaries, 120 error components.')

