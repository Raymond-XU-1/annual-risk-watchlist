"""Post-result controls. The number of active cases stays fixed inside each period in shuffles."""
from pathlib import Path
import csv,math,random,itertools,argparse,statistics
P=Path(__file__).resolve().parent
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def put(name,rows,save):
    p=P/name
    if save:
        with p.open('w',newline='') as f:
            w=csv.DictWriter(f,rows[0].keys(),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
    old=read(p)
    assert len(rows)==len(old)
    for r,o in zip(rows,old):
        for k,x in r.items():
            assert str(x)==o[k] or math.isclose(x,float(o[k]),abs_tol=1e-10)
def evaluate(data,target,method,cap,random_control=False):
    a=[]; changes=[];active=[];blocks={}
    for i,r in enumerate(data):
        b=float(r['price']);x=float(r['full']);y=float(r['actual']);g=r['group']!='split'
        q=min((1+cap)*b,max((1-cap)*b,x))
        if cap==.10 and 'cap' in r: assert abs((q if g else b)-float(r['cap']))<1e-12
        a.append(100*abs(b-y))
        changes.append(100*(abs(b-y)-abs(q-y)))
        blocks.setdefault(r['cohort'],[]).append(i)
        if g: active.append(i)
    delta=sum(changes[i] for i in active)
    sums=[sum(changes[i] for i in ids if i in active) for ids in blocks.values()]
    p=sum(abs(sum(w*x for w,x in zip(z,sums)))>=abs(delta)-1e-10
          for z in itertools.product([-1,1],repeat=len(sums)))/2**len(sums) if random_control else ''
    placebo=''
    if random_control:
        rng=random.Random(14122026)
        sets=[(ids,len(set(ids)&set(active))) for ids in blocks.values()]
        draws=20000
        placebo=sum(sum(changes[i] for ids,count in sets for i in rng.sample(ids,count))>=delta-1e-10
                    for _ in range(draws))/draws
    omit=[100*(delta-(changes[i] if i in active else 0))/(sum(a)-a[i]) for i in range(len(data))]
    return dict(target=target,method=method,limit=cap,n=len(data),active=len(active),price=sum(a)/len(a),
           all_capped=(sum(a)-sum(changes))/len(a),gate_capped=(sum(a)-delta)/len(a),
           gain_all=100*sum(changes)/sum(a),gain_gate=100*delta/sum(a),min_omit=min(omit),max_omit=max(omit),
           wins=sum(changes[i]>1e-9 for i in active),losses=sum(changes[i]<-1e-9 for i in active),
           p_by_cohort=p,random_as_good=placebo)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--refresh',action='store_true')
    save=parser.parse_args().refresh
    a=read(P/'predictions.csv')
    z=[]
    for t in ['down','total']:
        for m in ['rolling','regression','market','median']:
            d=[r for r in a if r['target']==t and r['method']==m]
            assert len(d)==55
            for k in [.05,.10,.15,.20]:
                z.append(evaluate(d,t,m,k,k==.1))
    put('cap_controls.csv',z,save)
    if save:
        old=read(P.parents[1]/'post_presentation/programme/consensus/results/predictions.csv')
        extra=[dict(case=r['case'],actual=r['actual'],cohort=r['sample'],group='apply' if int(r['unanimous']) else 'split',
                    price=r['base'],full=r['always']) for r in old if r['sample']!='External']
        put('other_dates.csv',extra,True)
    extra=read(P/'other_dates.csv')
    put('extra_controls.csv',[evaluate([r for r in extra if r['cohort']==k],'down','rolling',.1)
                              for k in ['NewDates','Historical','Repaired']],save)
    print('PASS 32 sensitivities, 160,000 random allocations, three non-pooled groups.')

