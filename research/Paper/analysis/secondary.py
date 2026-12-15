"""Separate loss diagnostics on the same 55 cases. Do not select by these losses."""
from pathlib import Path
import math,csv,statistics as s, random, argparse
P=Path(__file__).resolve().parent
def read(n):
    with (P/(n+'.csv')).open() as f:return list(csv.DictReader(f))
records=read('predictions')
votes={z['case']:z for z in read('votes')}
def table():
    rows=[]
    for t in ('down','total'):
        for name in ('rolling','regression','market','median'):
            d=[x for x in records if x['target']==t and x['method']==name]
            assert len(d)==len(votes)==55
            orig=[];new=[];gain=[];blocks={};hit=0;changed=0;sav=[]
            for j,r in enumerate(d):
                y,b,a,g=[float(r[k]) for k in ('actual','price','full','cap')]
                q=max(.9*b,min(a,b*1.1))
                u=int(votes[r['case']]['unanimous'])
                assert abs(u*q+(1-u)*b-g)<1e-10
                blocks.setdefault((r['cohort'],votes[r['case']]['lead']),[]).append(j)
                orig.append(100*(b-y));new.append(100*(g-y))
                gain.append(abs(b-y)-abs(q-y))
                sav.append(abs(b-y)-abs(g-y))
                if u and abs(g-a)>1e-10:changed+=1
            sets=[(group,sum(d[i]['group']!='split' for i in group)) for group in blocks.values()]
            rng=random.Random(1412)
            limit=sum(sav)-1e-10
            for _ in range(20000):
                hit+=sum(gain[i] for subset,n in sets for i in rng.sample(subset,n))>=limit
            def rms(z):return math.sqrt(s.mean(a*a for a in z))
            rows.append(dict(target=t,method=name,cap_binds=changed,price_rmse=rms(orig),cap_rmse=rms(new),
                     squared_skill=1-(rms(new)/rms(orig))**2,price_median=s.median(map(abs,orig)),
                     cap_median=s.median(map(abs,new)),random_period_and_label=hit/20000))
    return rows
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--refresh',action='store_true')
    rows=table()
    if a.parse_args().refresh:
        with (P/'secondary.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,rows[0].keys(),lineterminator='\n')
            w.writeheader();w.writerows(rows)
    check=read('secondary')
    assert len(rows)==len(check)
    for r,o in zip(rows,check):
        for k,x in r.items():
            assert str(x)==o[k] or math.isclose(x,float(o[k]),abs_tol=1e-10)
    print('PASS 8 loss checks, 160,000 assignments conditional on filing period and first decision.')

