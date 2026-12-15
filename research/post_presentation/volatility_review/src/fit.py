"""Forward comparisons on the same issuers and filing dates."""
from market_fit import *
from collections import Counter

def design(rows,omit):
    text=ranks(rows,omit)
    def agent(pre):
        return np.array([[v[pre+k] for k in ('yes','unresolved','fin','amount','adverse')] for v in rows])
    orig=agent('');alt=agent('a_')
    return dict(terms=text,order=np.column_stack([text,arr(rows,'order')]),labels=orig[:,:2],
                events=orig,judged=alt,full=np.c_[text,orig],revised=np.c_[text,alt])

def prior(rows,task,mode,omit):
    a=np.array([x[origin(task)] for x in rows])
    b=np.array([x[end(task)] for x in rows])
    allow=np.array([x['ticker']!=omit for x in rows])
    schedule=[]
    for d in sorted(set(a)):
        i=np.flatnonzero(a==d)
        restrict=cutoff(d,mode)
        h=np.flatnonzero((b<restrict)&allow)
        assert not set(h).intersection(i)
        if len(h):assert max(b[h])<restrict<=d
        schedule.append((i,h))
    return schedule

def change(X,y,base,clock,task,style='plain',pen=80,details=None):
    v=base.copy()
    residual=y-base
    for i,h in clock:
        if len(h)<8:continue
        tr=X[h];m=tr.mean(0);s=np.maximum(.15,tr.std(0))
        z=(tr-m)/s
        b=residual[h]
        if style=='robust':
            mid=np.median(b)
            half=2.5*1.4826*np.median(abs(b-mid))
            b=np.clip(b,mid-half,mid+half)
        w=np.linalg.solve(z.T@z+np.eye(z.shape[1])*pen,z.T@b)
        v[i]+=((X[i]-m)/s)@w
        if details is not None:details.append((i,h,w))
    return v if task=='short' else np.maximum(.001,v)
def predict(rows,grid,task,mode='rolling',omit='',export=False):
    xx=design(rows,omit);y=arr(rows,level(task))
    base,book,clocks,bank,keys=price_models(rows,grid,task,mode,omit)
    schedule=prior(rows,task,mode,omit)
    res=base.copy()
    for b in ('incumbent','price','pool'):
        for k,X in xx.items():
            res[b+'_'+k]=change(X,y,base[b],schedule,task)
        for k in ['terms','full']:
            res[b+'_'+k+'_robust']=change(xx[k],y,base[b],schedule,task,'robust')
    res['original_events']=change(xx['events'][:,[0,2,1]],y,base['incumbent'],schedule,task,pen=20)
    # A matched comparison on the non-review historical observations only. All later cases stay in the output.
    known=np.array([v['label']!='review' for v in rows])
    for k in ['terms','full']:
        res['binary_history_'+k]=change(xx[k],y,base['pool'],[(i,h[known[h]]) for i,h in schedule],task)
    if export:
        for i,x in enumerate(keys):res['spec_'+x]=bank[:,i]
    return res,book,clocks,schedule

def execute(project,out):
    rows,grid=prepare(project,out)
    reference={(r['task'],r['case']):r for r in read(location(project)/'output/later_predictions.csv')}
    test=[i for i,r in enumerate(rows) if r['filed']>=split]
    assert len(test)==49 and len(set(rows[j]['ticker'] for j in test))==30
    saved=[];plans=[];alltime=[];specimens=[];err=[]
    issuers=sorted(set(r['ticker'] for r in rows))
    for j,mode in enumerate(['rolling','frozen','gap30']+issuers):
        exclude='' if j<3 else mode
        run=mode if not exclude else 'leave_issuer'
        for h in tasks:
            res,book,clocks,schedule=predict(rows,grid,h,run,exclude,mode=='rolling')
            plans.extend(q for q in book if q['selection_order'] or not exclude)
            if not exclude:alltime.extend(clocks)
            assert len(clocks) and all(x['last_mature']<x['cutoff'] for x in clocks)
            for i in test:
                q=rows[i]
                if exclude and q['ticker']!=exclude:continue
                past=next(t for ix,t in schedule if i in ix)
                assert len(past) and max(rows[a][end(h)] for a in past)<cutoff(q[origin(h)],run)
                if exclude:assert all(rows[a]['ticker']!=exclude for a in past)
                vals=dict(mode=run,task=h,case=q['case'],ticker=q['ticker'],quarter=q['quarter'],filed=q['filed'],
                    origin=q[origin(h)],last_text_target=max(rows[a][end(h)] for a in past),n_text=len(past),previous_vix=q['vix']*100,
                    original=q['label'],judged=q['a_lab'],actual=q[level(h)])
                z={k:v[i] for k,v in res.items() if not k.startswith('spec_')}
                assert all(np.isfinite(v) for v in z.values())
                saved.append(dict(vals,**z))
                if mode=='rolling':
                    prev=reference[h,q['case']]
                    for key,priorname in [('incumbent','incumbent'),('original_events','old_events'),('reference','reference')]:
                        err.append(abs(z[key]-float(prev[priorname])))
                    for nm,v in res.items():
                        if nm.startswith('spec_'):specimens.append(dict(task=h,case=q['case'],model=nm[5:],prediction=v[i],actual=vals['actual']))
        if j in (0,2,12,22,32):print('Forward estimation',j+1,'of 33 complete',flush=True)
    assert max(err)<1e-8,(max(err),sorted(err)[-4:])
    assert len({(r['case'],r['task'],r['mode']) for r in saved})==len(saved)==4*49*3
    write(out/'predictions.csv',saved)
    write(out/'base_candidates.csv',specimens)
    write(out/'development_selection.csv',plans)
    write(out/'price_timing.csv',alltime)
    return dict(incumbent_checks=len(err),max_deviation=float(max(err)),all_predictions=len(saved),distinct_forecasts=len(z),instruments=len(issuers))
if __name__=='__main__':print(execute(Path(sys.argv[1]),Path(sys.argv[2])))

