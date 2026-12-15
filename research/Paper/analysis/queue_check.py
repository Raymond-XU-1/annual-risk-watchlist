"""Independent check of the selection counts. Only dated scores are used to pick cases."""
import csv,datetime as dt,itertools
from pathlib import Path
from collections import Counter
import argparse
P=Path(__file__).resolve().parent
def read(name):
    with name.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def prepare():
    h=P.parents[1]/'post_presentation'
    a=read(h/'volatility_review/output/corrected_cost/reading_cost_cases.csv')
    b=read(h/'decision_study/output/dispatch.csv')
    keys=['price','score','original','volume_rank','fifo']
    rows=[]
    for r in a:
        x={k:r[k] for k in ('case','filed','label')}
        x['words']=r['words_in_two_extracts']
        for k in keys:
            v=[y for y in b if y['policy']=='week_expiry' and y['method']==k and y['case']==x['case'] and y['quota_per_5']=='2']
            assert len(v)==1
            x[k]=v[0]['score'] or 0
        x['longest']=int(x['words'])
        x['shortest']=-x['longest']
        rows.append(x)
    with (P/'arrivals.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,rows[0].keys(),lineterminator='\n')
        w.writeheader();w.writerows(rows)

def choose(rows,name,quota,mode):
    chosen=set()
    cost=0
    for date in sorted({r['filed'] for r in rows}):
        arrived=[r for r in rows if r['filed']<=date]
        cap=(len(arrived)*quota+2)//5 if mode!='words_only' else len(rows)
        allowed=sum(int(r['words']) for r in arrived)*quota//5
        fresh=[r for r in arrived if r['case'] not in chosen and
               (dt.date.fromisoformat(date)-dt.date.fromisoformat(r['filed'])).days<=7]
        for x in sorted(fresh,key=lambda r:(-float(r[name]),r['filed'],r['case'])):
            if len(chosen)>=cap:break
            if mode!='slots_only' and cost+int(x['words'])>allowed:continue
            cost+=int(x['words'])
            chosen.add(x['case'])
    return chosen,cost
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--refresh',action='store_true')
    if parser.parse_args().refresh:prepare()
    a=read(P/'arrivals.csv')
    assert len(a)==49 and sum(int(x['words']) for x in a)==1098727
    z=[r for r in read(P/'queue.csv') if r['judgment']=='label']
    for r in z:
        ids,c=choose(a,r['method'],int(r['capacity_pct'])//20,r['mode'])
        counts=Counter(x['label'] for x in a if x['case'] in ids)
        assert [len(ids),c,counts['yes'],counts['review']]==[int(r[k]) for k in ('selected','words_used','yes','unresolved')],r
    assert len(z)==63
    print('PASS 63 arrival and capacity replays from 49 dated inputs.')
    for x in sorted(a,key=lambda r:(r['filed'],r['case']))[:6]:
        print(x['case'], x['filed'],x['words'], x['score'],x['case'] in choose(a,'score',2,'slots_and_words')[0])

