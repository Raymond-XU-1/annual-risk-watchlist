"""Conditional label randomization. Every draw refits the correction at each forecast origin."""
from fit import *
from metrics_2b import v
def run(rows,grid,folder,reps=2000):
    rng=np.random.default_rng(13132026)
    X=design(rows,'')
    idx=np.flatnonzero([r['filed']>=split for r in rows])
    records=read(folder/'predictions.csv')
    from robust import gate_placebo
    statistics=[];raw=[];controls=[]
    assert np.all(np.diff([np.datetime64(z['filed']) for z in rows])>=np.timedelta64(0,'D'))
    for group in ['year','quarter']:
        groups=np.array([r['filed'][:4] if group=='year' else r['quarter'] for r in rows])
        plans=np.tile(np.arange(len(rows)),(reps+1,1))
        for s in sorted(set(groups)):
            block=np.flatnonzero(groups==s)
            plans[1:,block]=block[rng.random((reps,len(block))).argsort(axis=1)]
        for h in tasks:
            price=price_models(rows,grid,h)[0]['incumbent']
            y=arr(rows,level(h));residual=y-price
            schedule=prior(rows,h,'rolling','')
            saved=[r for r in records if r['task']==h and r['mode']=='rolling']
            for matrix,ref,model in [('events','incumbent','incumbent_events'),('full','incumbent_terms','incumbent_full')]:
                abserr=np.zeros((reps+1,len(idx)))
                output=np.zeros_like(abserr)
                for start in range(0,reps+1,250):
                    end_at=min(start+250,reps+1)
                    A=X['events'][plans[start:end_at]]
                    if matrix=='full':A=np.concatenate([np.broadcast_to(X['terms'],(len(A),len(rows),3)),A],2)
                    for current,history in schedule:
                        if current[0]<idx[0]:continue
                        assert len(history)>=8
                        M=A[:,history]
                        c=M.mean(1,keepdims=True)
                        s=np.maximum(M.std(1,keepdims=True),.15)
                        z=(M-c)/s
                        t=z.transpose(0,2,1)
                        gram=t@z+80*np.eye(z.shape[2])
                        b=np.linalg.solve(gram,t@residual[history,None])
                        est=price[current]+(((A[:,current]-c)/s)@b)[:,:,0]
                        if h!='short':est=np.maximum(.001,est)
                        output[start:end_at,np.searchsorted(idx,current)]=est
                assert max(abs(output[0]-v(saved,model)))<1e-9
                if h=='short':controls.extend(gate_placebo(saved,ref,output,group))
                error=np.mean(abs(output-y[idx][None,:]),axis=1)*100
                loss_ref=np.mean(abs(v(saved,ref)-y[idx]))*100
                gain=loss_ref-error
                exceed=sum(gain[1:]>=gain[0]-1e-12)
                statistics.append(dict(task=h,comparison=model,base=ref,shuffle_within=group,draws=reps,actual_gain_pp=gain[0],
                     random_mean_pp=gain[1:].mean(),random_p025=np.quantile(gain[1:],.025),random_p975=np.quantile(gain[1:],.975),
                     exceed=exceed,share_at_least=exceed/reps,add_one_tail=(exceed+1)/(reps+1)))
                raw.extend(dict(task=h,shuffle_within=group,model=model,draw=i+1,gain_pp=g) for i,g in enumerate(gain[1:]))
    write(folder/'placebo.csv',statistics);write(folder/'placebo_draws.csv',raw)
    write(folder/'conditional_placebo.csv',controls)
    return dict(refit_curves=len(raw),unique_shuffles=2*reps,controls=len(statistics),gate_controls=len(controls))
if __name__=='__main__':
    p=Path(sys.argv[1]);out=Path(sys.argv[2])
    print(run(*prepare(p,out),out))

