"""Reproduce the referee checks. Python standard library. Run with assertions enabled.
Optional --project PATH checks the thirty-company local input archive and writes a receipt
only when --save-receipt FILE is supplied. The paper archive contains no raw stock histories.
"""
import csv, argparse, hashlib, math, itertools, statistics as stats, bisect
from collections import defaultdict
from pathlib import Path
from queue_check import choose
D=Path(__file__).resolve().parent
def read(p):
    with p.open(encoding="utf-8-sig",newline="") as s:
        return list(csv.DictReader(s))
def data(name):
    return read(D/(name+".csv"))
def bykey(x):
    y=list(x)
    a={r["case"]:r for r in y}
    assert len(y)==len(a)
    return a
def near(x,y):
    assert abs(float(x)-float(y))<1e-10,(x,y)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def recalc(root,rows):
    root=root.resolve()
    folder=root/'research/local_inputs'
    src=root/'post_presentation/djia30_review/IEDA4000H_Experiments/inputs/market.csv'
    market=bykey(read(src))
    cal=[x['date'] for x in read(folder/'sessions.csv')]
    assert cal==sorted(set(cal))
    for k,row in rows.items():
        m=market[k]
        assert row['filed']==m['filed']
        f=(folder/m['source']).resolve()
        assert f.is_relative_to(folder)
        prices=read(f)
        pp={v['date']:float(v['adjusted_close']) for v in prices}
        assert len(pp)==len(prices) and list(pp)==sorted(pp)
        assert all(v>0 and math.isfinite(v) for v in pp.values())
        lo=bisect.bisect_left(cal,row['filed'])
        hi=bisect.bisect_right(cal,row['filed'])
        history=cal[lo-64:lo]
        future=cal[hi+20:hi+63]
        assert history[-1]==m['last_pre'] and len(history)==64 and len(future)==43
        assert future[0]==m['end_short'] and future[-1]==m['end_main']
        def returns(days):
            return [math.log(pp[b]/pp[a]) for a,b in zip(days,days[1:])]
        h=returns(history)
        z=returns(future)
        yield dict(case=k,prior_end=history[-1],origin=future[0],start=future[1],end=future[-1],
                   pre_count=len(h),pre_sum=math.fsum(h),pre_squares=math.fsum(v*v for v in h),
                   n=len(z),total=math.fsum(z),squares=math.fsum(v*v for v in z),
                   negative=math.fsum(v*v for v in z if v<0),source_sha256=sha(f))
def flip(vals):
    # All sign patterns are equally weighted, including ties. Zero groups do not change the result.
    vals=[x for x in vals if abs(x)>1e-12]
    assert len(vals)<=23,len(vals)
    obs=abs(math.fsum(vals))
    def sums(x):
        return [math.fsum(j) for j in itertools.product(*[(-v,v) for v in x])]
    left=sums(vals[:len(vals)//2])
    right=sums(vals[len(vals)//2:])
    hits=sum(abs(x+y)>=obs-1e-10 for x in left for y in right)
    return len(vals),hits,2**len(vals),hits/(2**len(vals))
def components(obs):
    groups=[]
    for start,end,delta in sorted(obs):
        if not groups or groups[-1][1]<start:
            groups.append([start,end,[]])
        a=groups[-1];a[1]=max(a[1],end);a[-1].append(delta)
    return groups
def summary(tag,obs):
    gr=components(obs)
    sums=[math.fsum(x[-1]) for x in gr]
    sav=math.fsum(sums)/len(obs)
    check = {
        'Price update': (0.991957,11,400,2048),
        'rolling price minus agreement': (-0.178399,2,4,4),
        'rolling full minus agreement': (0.096896,2,2,4),
        'regression price minus cap': (0.138834,2,2,4),
        'regression all minus cap': (0.070444,2,2,4)
    }
    assert (round(sav,6),len(gr),*flip(sums)[1:3])==check[tag]
    if tag=='Price update':
        assert sum(v>0 for v in sums)==10 and sum(len(g[-1])==1 for g in gr)==4
        largest=next(g for g in gr if len(g[-1])==57)
        assert round(math.fsum(largest[-1]))==158 and round(math.fsum(sums))==217
    if tag=='regression all minus cap':
        assert [round(stats.mean(g[-1]),3) for g in gr]==[.116,.016]
    print(tag,"N",len(obs),"pp saved",round(sav,6),"groups",len(gr),"flip",flip(sums))
    print("time groups",[(x[0],x[1],len(x[-1]),round(stats.mean(x[-1]),6)) for x in gr])
    return sav,len(gr),flip(sums)[-1]
def main():
    if not __debug__:raise ValueError("Enable assertions")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project',type=Path)
    p.add_argument('--save-receipt',type=Path)
    a=p.parse_args()
    if a.save_receipt and not a.project:p.error("The original project is required to generate the receipt")
    arr=bykey(data('arrivals'))
    assert len(arr)==49
    reg=bykey(r for r in data("register") if r["case"] in arr)
    tot,down=[bykey(r for r in data("inputs") if r['case'] in arr and r['task']==task) for task in ('total','down')]
    assert arr.keys()==reg.keys()==down.keys()==tot.keys()
    check=list(recalc(a.project,arr)) if a.project else data("dow_receipt")
    assert set(bykey(check))==set(arr)
    def stdev(s,q,n):return math.sqrt(252*(float(q)-float(s)**2/n)/(n-1))
    gaps=[]
    for r in check:
        k=r['case']
        assert r['prior_end']<arr[k]['filed']<r['origin']<r['start']<r['end']
        assert int(r['pre_count'])==63 and int(r['n'])==42
        assert all((r['origin'],r['start'],r['end'])==(z[k]['asof'],z[k]['start'],z[k]['end']) for z in (tot,down))
        for x,y in [(stdev(r['pre_sum'],r['pre_squares'],63),arr[k]['price']),
                    (stdev(r['total'],r['squares'],42),tot[k]['actual']),
                    (math.sqrt(252*float(r['negative'])/42),down[k]['actual'])]:
            gaps.append(abs(x-float(y)));near(x,y)
    print("Verified",len(gaps),"market quantities with max decimal difference",max(gaps))
    if a.save_receipt:
        with a.save_receipt.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=check[0],lineterminator='\n')
            w.writeheader();w.writerows(check)
    lab={k for k in arr if arr[k]["label"]=="yes"}
    doubtful={k for k in arr if arr[k]["label"]=="review"}
    op={k for k in arr if int(reg[k]['stage'])>=2}
    cash={k for k in arr if int(reg[k]['stage'])==3}
    assert cash<=op<=lab
    spike={k for k in arr if float(tot[k]['actual'])>=1.5*float(arr[k]['price'])}
    alert={k for k in arr if float(down[k]['actual'])>=.25}
    print("policy, assigned, positive, operating or financial, financial, total spike, downside alert")
    expected={
        'universe':[49,20,15,10,15,20],
        'score':[20,12,10,6,6,7], 'price':[20,9,6,4,4,10],
        'volume_rank':[20,9,7,5,5,8], 'original':[20,10,6,4,6,7],
        'fifo':[20,8,5,4,7,6], 'longest':[20,7,4,2,4,6],
        'shortest':[20,7,4,3,6,9]}
    assert len(lab & alert)==11 and len(alert-lab)==9
    print("Subsequent downside outcomes at or above 25% among Yes and other cases",len(lab&alert),len(alert-lab))
    def counts(name,ids):
        out=[len(ids&v) for v in [set(arr),lab,op,cash,spike,alert]]
        assert out==expected[name],(out,expected[name])
        print(name,*out)
        return out
    counts('universe',set(arr))
    masks={}
    for policy in ['score','price','volume_rank','original','fifo','longest','shortest']:
        selected,_=choose(list(arr.values()),policy,2,'slots_and_words')
        assert len(selected)==20
        assert selected=={r["case"] for r in data('allocation') if r["mode"]=="slots_and_words" and r["method"]==policy}
        masks[policy]=selected
        counts(policy,selected)
    for alt in ('price','volume_rank'):
        d=defaultdict(int)
        score=masks['score']
        c=masks[alt]
        for k in lab:d[reg[k]["ticker"]]+=int(k in score)-int(k in c)
        lo=sum(d.values())-len(doubtful&(c-score))
        hi=sum(d.values())+len(doubtful&(score-c))
        resolutions=[]
        for flags in itertools.product((0,1),repeat=len(doubtful)):
            positive=lab|{key for key,flag in zip(sorted(doubtful),flags) if flag}
            resolutions.append(len(positive & score)-len(positive & c))
        assert len(resolutions)==64 and (min(resolutions),max(resolutions))==(lo,hi)
        assert (lo,hi)==((2,5) if alt=='price' else (2,3))
        assert (len(lab&(score-c)),len(lab&(c-score)))==(6,3)
        assert flip(d.values())==(9,260,512,.5078125)
        print(alt,"only score",len(lab&(score-c)),"only comparator",len(lab&(c-score)),"issuer net",dict(sorted(d.items())))
        print("unresolved low and high",lo,hi,"issuer flip",flip(d.values()))
    freq={int(x["hits"]):int(x["draws"]) for x in data("random")}
    print("random count, mean, tail",sum(freq.values()),sum(k*n for k,n in freq.items())/sum(freq.values()),sum(n for k,n in freq.items() if k>=12))
    assert (sum(freq.values()),sum(k*n for k,n in freq.items()),sum(n for k,n in freq.items() if k>=12))==(10000,85723,150)
    family=sorted(data("family"),key=lambda r:float(r['period_flip_p']))
    assert len(family)==36 and float(family[0]['period_flip_p'])==.125
    adjusted=0.
    for i,r in enumerate(family):
        adjusted=max(adjusted,min(1.,(36-i)*float(r['period_flip_p'])))
        near(adjusted,r['holm_36'])
    print("Holm contrasts",len(family),"minimum raw",family[0]['period_flip_p'],"minimum adjusted",min(float(r['holm_36']) for r in family))
    prices=[r for r in data("matched_prices") if r["matched"]=='1']
    assert len(prices)==219
    def loss(a,b):return abs(float(a)-float(b))*100
    def diff(r,x,y):return loss(r["actual"],r[x])-loss(r["actual"],r[y])
    summary("Price update",[(r["start_long"],r["end_main"],diff(r,'filed_blend','blend')) for r in prices])
    bounds=bykey(r for r in data('inputs') if r['cohort'] in ('Feb','Offcycle') and r['task']=='down')
    vote=bykey(data('votes'))
    assert set(vote)==set(bounds)
    for method in ['rolling','regression']:
        est=[r for r in data("predictions") if r["target"]=="down" and r["method"]==method]
        assert len(est)==55 and set(bykey(est))==set(bounds)
        for r in est:
            t=bounds[r['case']]
            v=vote[r['case']]
            r['vote']=v['lead'] if v['lead']==v['alpha']==v['beta'] else 'split'
            assert (r["vote"]=="split")== (r["group"]=="split") and r["vote"] in ("yes","no","split")
            assert t['start']>r["asof"]==t['asof']
            near(t['actual'],r["actual"])
            b,u=float(r['price']),float(r['full'])
            capall=min(1.1*b,max(.9*b,u))
            r['all']=capall
            near(r["cap"],b if r['group']=='split' else capall)
        for x,y in [('price','agreement'),('full','agreement')] if method=='rolling' else [('price','cap'),('all','cap')]:
            summary(method+" "+x+" minus "+y,[(bounds[r["case"]]['start'],bounds[r['case']]['end'],diff(r,x,y)) for r in est])
        for group,cohort in itertools.product(['yes','no','split'],['Feb','Offcycle']):
            zz=[r for r in est if r['cohort']==cohort and r['vote']==group]
            print(method,cohort,group,len(zz),"total pp saved",round(sum(diff(r,'price','agreement' if method=='rolling' else 'cap') for r in zz),6))
    print("Audit passed for seven schedules, 64 label resolutions, 36 corrected comparisons and five grouped forecasts.")
if __name__=="__main__":main()
