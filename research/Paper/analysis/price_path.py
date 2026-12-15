"""Optional input check with the private adjusted close archive. Only summaries are saved."""
import csv, math,statistics,sys
from pathlib import Path
from functools import lru_cache
s=Path(__file__).resolve().parents[1]/'study'
path=Path(sys.argv[1])/'research/local_inputs'
def read(f):
    with f.open(encoding='utf-8-sig',newline='') as inp:return list(csv.DictReader(inp))
sessions=[r['date'] for r in read(path/'sessions.csv')]
@lru_cache(None)
def prices(p):return {x['date']:float(x['adjusted_close']) for x in read(p)}
def vol(px,dates):
    return 100*math.sqrt(252)*statistics.stdev(math.log(px[b]/px[a]) for a,b in zip(dates,dates[1:]))
out=[]
for r in sorted(read(s/'history.csv'),key=lambda q:q['case']):
    dt=r['filed']
    pre=[d for d in sessions if d<dt][-64:]
    post=[d for d in sessions if d>dt][:63]
    assert len(pre)==64 and len(post)==63
    after=[sessions[sessions.index(post[0])-1]]+post[:21]
    span=set(pre+after+post)
    y=next(prices(p) for p in [path/(r['ticker']+k) for k in ('.csv','_yahoo_2026_06.csv')] if p.is_file() and span<=prices(p).keys())
    a,b,c=map(lambda z:vol(y,z),[pre,after,post[20:]])
    m=prices(path/'SPY.csv')
    assert post[20]==r['end_short'] and post[-1]==r['end_main']
    for x,k in [(a,'base'),(c,'level'),(b-a-vol(m,after)+vol(m,pre),'excess')]:
        assert abs(x-100*float(r[k]))<1e-7,(r['case'],k,x,r[k])
    out.append([r['case'],a,b,c])
with (s/'path.csv').open('w',newline='') as file:
    w=csv.writer(file,lineterminator='\n');w.writerow(['case','prior','first','later']);w.writerows(out)
print('Checked 119 windows from daily adjusted closes and SPY.')
