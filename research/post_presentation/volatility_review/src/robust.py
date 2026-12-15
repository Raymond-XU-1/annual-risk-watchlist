"""Exploratory checks. Only the two columns marked observed are realized outcomes."""
from fit import *
from metrics_2b import v,metrics,contrast
import math
def weights(lag):
    w={'always':np.ones(len(lag)),'inverse20':(lag>=20)*1.,'linear15to25':np.clip((25-lag)/10,0,1)}
    for k in [16,18,20,22,24]:w['lt'+str(k)]=(lag<k)*1.
    w['none']=np.zeros(len(lag))
    return w

def gate_placebo(saved,ref,output,group):
    lag=v(saved,'previous_vix')
    target=v(saved,'actual')
    a=v(saved,ref)
    gain={}
    for name,w in weights(lag).items():
        forecast=a+(output-a)*w
        gain[name]=100*(np.mean(abs(a-target))-np.mean(abs(forecast-target),axis=1))
    best=np.max(np.column_stack(list(gain.values())),axis=1)
    summary=[]
    for name,g in list(gain.items())+[('best_of_family',best)]:
        tail=(g[1:]>=g[0]-1e-12).sum()
        adjusted=(best[1:]>=g[0]-1e-12).sum()
        summary.append(dict(shuffle_within=group,baseline=ref,rule=name,observed_gain=g[0],reps=len(g)-1,
                 at_least=tail,p_single=(1+tail)/len(g),at_least_after_search=adjusted,
                 p_best_of_family=(1+adjusted)/len(g)))
    return summary

def effects(out):
    data=read(out/'predictions.csv')
    shock={r['case'] for r in read(out/'shock_cases.csv') if int(r['contains_peak'])}
    table=[]
    for rule in ['rolling','frozen','gap30','leave_issuer']:
        g=[x for x in data if x['task']=='short' and x['mode']==rule]
        for comparison,b,k in [('verdict','incumbent','incumbent_labels'),('text','incumbent','incumbent_terms'),
            ('event','incumbent','incumbent_events'),('alternative_event','incumbent','incumbent_judged'),
            ('increment_on_text','incumbent_terms','incumbent_full')]:
            for name,w in weights(v(g,'previous_vix')).items():
                if name=='none':continue
                pred=v(g,b)+w*(v(g,k)-v(g,b))
                group=[dict(r,test=i) for r,i in zip(g,pred)]
                for quarter in ['none']+sorted({x['quarter'] for x in group}):
                    part=[r for r in group if r['quarter']!=quarter]
                    c,delta=contrast(part,b,'test')
                    table.append(dict(training=rule,comparison=comparison,rule=name,omit_quarter=quarter,
                        n=len(part),mae_before=c['mae_before'],mae_after=c['mae_after'],gain_pp=c['gain_pp'],
                        pct=c['pct'],wins=c['wins'],losses=c['losses']))
    write(out/'conditional_controls.csv',table)
    loss=[]
    obs=read(out/'calibration_rows.csv')
    for h in ['medium','update']:
        for rule in ['rolling','gap30','frozen']:
            based=[x for x in obs if x['task']==h and x['training']==rule]
            before={x['case']:float(x['price']) for x in based if x['method']=='plain'}
            for adjust in ['plain','mean_ratio']:
                new=[dict(x,unadjusted=before[x['case']]) for x in based if x['method']==adjust]
                for subset in ['all','includes_peak','excludes_peak','2025','2026']:
                    group=[r for r in new if subset=='all' or (subset in ['2025','2026'] and
                           any(s['case']==r['case'] and s['filed'][:4]==subset for s in data)) or
                           (subset=='includes_peak' and r['case'] in shock) or (subset=='excludes_peak' and r['case'] not in shock)]
                    c,g=contrast(group,'price','events')
                    p,u=contrast(group,'unadjusted','price')
                    loss.append(dict(task=h,training=rule,method=adjust,subset=subset,n=len(group),
                            unadjusted=p['mae_before'],price=c['mae_before'],events=c['mae_after'],
                            borrowed_gain=p['gain_pp'],additional_gain=c['gain_pp'],price_wins=p['wins'],event_wins=c['wins'],
                            underpredictions=sum(v(group,'price')<v(group,'actual'))))
    write(out/'shared_market.csv',loss)
    return dict(controls=len(table),slices=len(loss))

def price_features(folder,dates,cache,r):
    """Reconstruct an eligible price panel for dates outside the filing study."""
    name=r['source'];day=r['filed'];j=bisect_left(dates,day)
    before=dates[j-253:j];after=dates[j:j+64]
    assert len(before)==253 and len(after)==64 and after[0]==day
    vol=lambda v:np.std(v,ddof=1)*sqrt(252)
    z={};base={}
    for code,file in [('f',name),('m','SPY.csv')]:
        if file not in cache:
            series=read(folder/file)
            cache[file]={s['date']:float(s['adjusted_close']) for s in series}
            assert len(cache[file])==len(series)
        prices=cache[file]
        if any(d not in prices for d in before+after):return None
        past=np.diff(np.log([prices[d] for d in before]))
        future=np.diff(np.log([prices[d] for d in after]))
        base[code]=past
        if code=='f':z['medium']=vol(future[21:])
        z['stock21' if code=='f' else 'spy21']=vol(future[:21])
        z[code+'_post_return']=sum(future[:21]);z[code+'_end5']=vol(future[16:21])
        for n in [5,21,63,252]:z[code+'v'+str(n)]=vol(past[-n:])
        w=past[-63:];c=np.median(w);half=np.median(abs(w-c))*1.4826*2.5
        z[code+'win63']=vol(np.clip(w,c-half,c+half))
        z[code+'med252']=np.median([vol(block) for block in np.split(past,12)])
        z[code+'drop63']=vol(np.delete(w,np.argmax(abs(w))))
        z[code+'abs63']=np.mean(abs(w))*sqrt(math.pi*126)
        z[code+'bipower']=sqrt(126*math.pi*np.mean(abs(w[1:]*w[:-1])))
        z[code+'ret21']=past[-21:].sum();z[code+'ret63']=w.sum();z[code+'jump']=max(abs(past[-21:]))
    for n in [63,252]:
        f=base['f'][-n:];m=base['m'][-n:];beta=np.cov(f,m)[0,1]/np.var(m,ddof=1)
        z['beta'+str(n)]=beta;z['idio'+str(n)]=vol(f-beta*m)
    return dict(case=r['case'],ticker=r['ticker'],source=r['source'],filed=day,last_pre=before[-1],
                end_short=after[21],start_long=after[22],end_main=after[-1],**z)

def future_price_check(p,rows,grid,out):
    sys.path.insert(0,str(p/'post_presentation/decision_study/src'))
    from forecasting import basis
    folder=p/'research/local_inputs'
    calendar=[r['date'] for r in read(folder/'SPY.csv')]
    assert calendar==sorted(set(calendar))
    issuers={r['ticker']:r['source'] for r in rows}
    # Some earlier filings had older price vintages. Carry the most recent filing's file forward.
    assert len(issuers)==30 and all(issuers[r['ticker']]==r['source'] for r in rows if r['filed']>=split)
    start=max(r['end_main'] for r in rows)
    cache={};controls=[]
    for r in rows:
        if r['filed']<split:continue
        z=price_features(folder,calendar,cache,r)
        for k,value in z.items():
            if type(value)==str:assert r[k]==value
            else:controls.append(abs(value-r[k]))
    assert max(controls)<1e-9
    panel=[];missing=[];prev=start
    for day in calendar[bisect_right(calendar,start):len(calendar)-63:42]:
        for issuer,name in sorted(issuers.items()):
            z=price_features(folder,calendar,cache,dict(case=issuer+'@'+day,filed=day,source=name,ticker=issuer))
            if z is None:
                missing.append(dict(origin=day,ticker=issuer,source=name,last_available=max(cache[name])))
            else:
                assert prev<z['start_long']
                panel.append(z)
        prev=panel[-1]['end_main']
    assert panel
    y=np.log(arr(grid,'medium'))
    ends=np.array([v['end_main'] for v in grid])
    tests=[];summary=[]
    for task in ['medium','update']:
        fresh=task=='update';Z=np.array([basis(v,fresh) for v in grid])
        for r in panel:
            t=r[origin(task)]
            past=ends<t;assert max(ends[past])<t
            X=Z[past];Y=y[past];c=X.mean(axis=0);s=X.std(axis=0);s[s<1e-8]=1
            z=(X-c)/s
            b=np.linalg.lstsq(np.vstack([z,np.eye(z.shape[1])*sqrt(60)]),np.r_[Y-Y.mean(),np.zeros(z.shape[1])],rcond=None)[0]
            smear=np.mean(np.exp(Y-Y.mean()-z@b))
            plain=np.exp(Y.mean()+((basis(r,fresh)-c)/s)@b)
            tests.append(dict(task=task,ticker=r['ticker'],anchor=r['filed'],information_cut=t,last_grid_target=max(ends[past]),
                 start=r['start_long'],end=r['end_main'],actual=r['medium'],reference=r['fv63'],plain=plain,corrected=plain*smear))
        for date_key in ['all']+sorted({s['filed'] for s in panel}):
            group=[a for a in tests if a['task']==task and date_key in ('all',a['anchor'])]
            for method in ['reference','plain','corrected']:
                summary.append(dict(task=task,anchor=date_key,method=method,**metrics(group,method)))
    write(out/'later_price_predictions.csv',tests);write(out/'later_price_scores.csv',summary)
    if missing:write(out/'later_price_gaps.csv',missing)
    return dict(origins=sorted({s['filed'] for s in panel}),n=len(panel),missing=len(missing),controls=len(controls),max_delta=max(controls))

