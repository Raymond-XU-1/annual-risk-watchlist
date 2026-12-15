"""Audit the comparison arithmetic on compact derived records. No network or dependencies."""
from statistics import mean
from pathlib import Path
import csv, math
from collections import Counter

def read(path):
    with path.open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))

def calculate(folder):
    flows=read(folder/'arrivals.csv')
    assert len(flows)==len({s['id'] for s in flows})==49
    byid={x['id']:x for x in flows}
    order=read(folder/'priority.csv')
    all_days=sorted({int(x['day']) for x in flows})
    methods=('price','changes','disclosure')
    assert len(order)==len(all_days)
    costs={k:int(s['words']) for k,s in byid.items()}
    report=[]
    for word_limit in (False,True):
        for method in methods:
            assigned=[];seen=set()
            for d,p in zip(all_days,order):
                assert int(p['day'])==d
                seen.update(s['id'] for s in flows if int(s['day'])==d)
                ready={k for k in seen if d-int(byid[k]['day'])<=7}
                ranked=p[method].split()
                assert set(ranked)==ready and len(ranked)==len(ready)
                slots=round(.4*len(seen))
                avail=sum(costs[k] for k in seen)*2//5
                for ix in ranked:
                    if len(assigned)>=slots:break
                    if ix in assigned:continue
                    if word_limit and costs[ix]+sum(costs[k] for k in assigned)>avail:continue
                    assigned.append(ix)
                assert len(assigned)<=slots
                if word_limit:assert sum(costs[k] for k in assigned)<=avail
            counts={label:sum(byid[k][label]=='yes' for k in assigned) for label in ['original','second_mix','third_mix']}
            report.append(dict(cap='slots and words' if word_limit else 'slots',rule=method,
                      assigned=len(assigned),words=sum(costs[k] for k in assigned),**counts))
    assert [x['original'] for x in report]==[11,15,15,9,9,11]
    losses=read(folder/'absolute_errors.csv')
    assert len(losses)==49
    maes={k:mean(float(v[k]) for v in losses) for k in losses[0]}
    assert all(math.isfinite(float(v)) and float(v)>=0 for row in losses for v in row.values())
    expected=[5.143,5.119,5.111,10.424,10.471,10.425,9.694,9.521]
    assert [round(v,3) for v in maes.values()]==expected
    votes=read(folder/'ratings.csv')
    assert len(votes)==24
    agree=[sum(r[a]==r[b] for r in votes) for a,b in [('a','b'),('a','c'),('b','c')]]
    unanimous=sum(len(set(r.values()))==1 for r in votes)
    assert agree==[15,17,19] and unanimous==14
    return report,maes,agree,unanimous

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Use a normal Python interpreter with assertions enabled.')
    report,maes,agree,unanimous=calculate(Path(__file__).resolve().parent)
    for item in report:print(' | '.join(f'{k}={v}' for k,v in item.items()))
    for name,value in maes.items():print(f'{name:25} {value:.4f} pp')
    print(f'Agreements AB, AC, BC out of 24 = {agree}. All three agree in {unanimous}.')
    print('Arithmetic checks passed.')

