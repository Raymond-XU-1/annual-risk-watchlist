"""Secondary diagnostics after observing the late sample. Never feed these into base selection."""
from fit import *
from metrics_2b import v,metrics,contrast,cluster

def gates(rows,grid,out,records):
    early=predict(rows,grid,'short')[0]
    prior_rows=[dict(task='short',case=r['case'],ticker=r['ticker'],quarter=r['quarter'],filed=r['filed'],
              previous_vix=r['vix']*100,actual=r['short'],**{k:early[k][i] for k in ('incumbent','incumbent_events','reference')})
              for i,r in enumerate(rows) if r['ready'] and r['end_short']<split]
    assert len(prior_rows)==62
    table=[];book=[];rg=np.random.default_rng(20261213)
    for rule in ['earlier','rolling','gap30','frozen','leave_issuer']:
        obs=prior_rows if rule=='earlier' else [x for x in records if x['task']=='short' and x['mode']==rule]
        lag=v(obs,'previous_vix')
        weights={'always':np.ones(len(obs)),'inverse20':lag>=20,'linear15to25':np.clip((25-lag)/10,0,1)}
        for k in [16,18,20,22,24]:weights['lt'+str(k)]=lag<k
        a=v(obs,'incumbent');b=v(obs,'incumbent_events')
        for name,w in weights.items():
            g=a+w*(b-a)
            part=[dict(x,proposed=pred,weight=float(z)) for x,pred,z in zip(obs,g,w)]
            book.extend(dict(training=rule,rule=name,**{k:r[k] for k in ('case','filed','previous_vix','weight','actual','incumbent','incumbent_events','proposed')}) for r in part)
            for sub in ['all']+sorted({r['filed'][:4] for r in obs}):
                t=[r for r in part if sub=='all' or r['filed'][:4]==sub]
                c,delta=contrast(t,'incumbent','proposed')
                uncertainty={k:'' for k in ('ticker_low','ticker_high','quarter_low','quarter_high')}
                if sub=='all':
                    for var in ['ticker','quarter']:
                        u=cluster(t,delta,rg,var)
                        for tail in ['_low','_high']:uncertainty[var+tail]=u[var+tail]
                table.append(dict(training=rule,rule=name,subset=sub,n=len(t),applied=sum(r['weight']>0 for r in t),
                            price_mae=c['mae_before'],always_mae=metrics(t,'incumbent_events')['mae'],mae=c['mae_after'],
                            pct=c['pct'],gain_pp=c['gain_pp'],wins=c['wins'],losses=c['losses'],r2=metrics(t,'proposed')['r2'],
                            **uncertainty))
    write(out/'conditional_diagnostics.csv',table)
    write(out/'conditional_rows.csv',book)
    return len(table)

def shocks(p,rows,out,records):
    stock={r['case']:r for r in rows}
    spy=read(p/'research/local_inputs/SPY.csv')
    dates=[t['date'] for t in spy];assert dates==sorted(set(dates))
    daily=dict(zip(dates[1:],np.diff(np.log(arr(spy,'adjusted_close')))))
    test=[r for r in rows if r['filed']>=split]
    periods={r['case']:[d for d in daily if r['start_long']<=d<=r['end_main']] for r in test}
    assert all(len(w)==42 for w in periods.values())
    window=set(d for w in periods.values() for d in w)
    peak=max(window,key=lambda d:abs(daily[d]))
    raw=[];table=[]
    for task,pre in [('medium',''),('update','u_')]:
        obs=[r for r in records if r['mode']=='rolling' and r['task']==task]
        for rec in obs:
            r=stock[rec['case']]
            beta=.7*r[pre+'b']+.3
            noise=.5*(r[pre+'idmed']+r[pre+'res'])
            unknown=np.sqrt(noise**2+(beta*r['real_market'])**2)
            raw.append(dict(task=task,case=r['case'],quarter=r['quarter'],start=r['start_long'],end=r['end_main'],
                       contains_peak=int(peak in periods[r['case']]),peak_date=peak,beta=beta,noise=noise,
                       future_spy=r['real_market'],price=float(rec['incumbent']),actual=r['medium'],
                       factor_iv=float(rec['factor_iv']),unavailable_future_spy=unknown))
        for group,keep in [('all',lambda r:True),('2025_Q1',lambda r:r['quarter']=='2025Q1'),
                           ('other_quarters',lambda r:r['quarter']!='2025Q1'),('includes_peak',lambda r:r['contains_peak']),
                           ('excludes_peak',lambda r:not r['contains_peak'])]:
            part=[r for r in raw if r['task']==task and keep(r)]
            y=v(part,'actual');market=v(part,'future_spy');price=v(part,'price')
            table.append(dict(task=task,subset=group,n=len(part),actual_vol=100*y.mean(),future_spy_vol=100*market.mean(),
                         price_mae=100*np.mean(abs(y-price)),price_bias=100*(price-y).mean(),
                         factor_iv_mae=100*np.mean(abs(y-v(part,'factor_iv'))),
                         unavailable_future_spy_mae=100*np.mean(abs(y-v(part,'unavailable_future_spy'))),
                         error_market_corr=np.corrcoef(y-price,market)[0,1] if np.ptp(market)>1e-10 else ''))
    write(out/'shock_diagnostics.csv',table)
    write(out/'shock_cases.csv',raw)
    return dict(peak=peak,log_return=float(daily[peak]),exposed=table[3]['n'],union_sessions=len(window))

def retransformation(p,rows,grid,out,records):
    sys.path.insert(0,str(p/'post_presentation/decision_study/src'))
    from forecasting import basis
    study=[];logbook=[]
    target=np.log(arr(grid,'medium'));ends=np.array([g['end_main'] for g in grid])
    later=np.array([r['filed']>=split for r in rows]);n=len(rows)
    residual_design=design(rows,'')
    for h in ('medium','update'):
        fresh=h=='update'
        Z=np.array([basis(z,fresh) for z in grid])
        rhs=np.array([basis(z,fresh) for z in rows])
        when=np.array([r[origin(h)] for r in rows])
        for mode in ['rolling','gap30','frozen']:
            group=[r for r in records if r['task']==h and r['mode']==mode]
            assert [r['case'] for r in group]==[r['case'] for r in rows if r['filed']>=split]
            base=np.empty(n);smear=np.ones(n);med=np.ones(n)
            for d in sorted(set(when)):
                past=ends<cutoff(d,mode);ix=when==d
                X=Z[past];y=target[past];c=X.mean(0);s=X.std(0);s[s<1e-8]=1
                xx=(X-c)/s
                w=np.linalg.solve(xx.T@xx+60*np.eye(xx.shape[1]),xx.T@(y-y.mean()))
                errors=np.exp(y-y.mean()-xx@w)
                base[ix]=np.exp(y.mean()+((rhs[ix]-c)/s)@w)
                smear[ix]=errors.mean();med[ix]=np.median(errors)
            for i,r in enumerate(rows):
                if r['fallback']:base[i]=r['fv63'];smear[i]=med[i]=1.
            assert max(abs(base[later]-v(group,'incumbent')))<1e-9
            for name,scale in [('plain',np.ones(n)),('mean_ratio',smear),('median_ratio',med)]:
                b=base*scale
                pred={'price':b}
                for variant in ['events','judged']:
                    pred[variant]=change(residual_design[variant],arr(rows,'medium'),b,prior(rows,h,mode,''),h)
                current=[dict(r,**{k:x[i] for k,x in pred.items()}) for i,r in zip(np.flatnonzero(later),group)]
                if name=='plain':
                    for term in ['events','judged']:assert max(abs(v(current,term)-v(group,'incumbent_'+term)))<1e-9
                for j in pred:study.append(dict(task=h,training=mode,method=name,model=j,
                       avg_multiplier=scale[later].mean(),**metrics(current,j)))
                for i in np.flatnonzero(later):
                    logbook.append(dict(task=h,training=mode,method=name,case=rows[i]['case'],actual=rows[i]['medium'],
                        multiplier=scale[i],**{k:x[i] for k,x in pred.items()}))
    write(out/'calibration.csv',study);write(out/'calibration_rows.csv',logbook)
    return len(study)

def perturb(rows,grid,out,records):
    # Change all unmatured response values on the observed path. This tests fit logic, not data-vendor revisions.
    checks=[]
    for task in tasks:
        g=[x for x in records if x['task']==task and x['mode']=='rolling']
        origins=sorted({r['origin'] for r in g})
        for d in [origins[0],origins[len(origins)//2],origins[-1]]:
            def hide(x):
                y=x.copy()
                if x[end(task)]>=d:
                    y[level(task)]=1.5+x[level(task)]
                    y['spy21' if task=='short' else 'real_market']=2.
                return y
            pert=predict(list(map(hide,rows)),list(map(hide,grid)),task)[0]
            prev={x['case']:x for x in g if x['origin']==d}
            dev=[abs(float(prev[r['case']][k])-a[i]) for i,r in enumerate(rows) if r['case'] in prev for k,a in pert.items()]
            assert max(dev)<1e-9
            checks.append(dict(task=task,origin=d,n_cases=len(prev),comparisons=len(dev),max_difference=max(dev)))
    write(out/'future_outcome_checks.csv',checks)
    return sum(x['comparisons'] for x in checks)

def run(p,rows,grid,out):
    records=read(out/'predictions.csv')
    return dict(conditional=gates(rows,grid,out,records),shocks=shocks(p,rows,out,records),
                calibration=retransformation(p,rows,grid,out,records),future_checks=perturb(rows,grid,out,records))
if __name__=='__main__':
    p=Path(sys.argv[1]);out=Path(sys.argv[2]);print(run(p,*prepare(p,out),out))

