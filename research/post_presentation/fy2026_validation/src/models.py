"""No fitting on extension outcomes except the explicitly marked sequential check."""
from panel import *
from collections import Counter
from itertools import product

def predict_adjust(train,test,base='price',target='short',style='ordinary',penalty=80,scale=False,coding='all',exclude='',drop=''):
    end='end_short' if target=='short' else 'end_main'
    h=[z for z in train if z[end] and z[end]<test['filed'] and z['ticker']!=exclude]
    if len(h)<8:return test[base]
    def flags(x):
        if coding=='grouped':
            rich=int(x['yes'] and (x['fin'] or x['amount'] or x['adverse']))
            return [x['yes']-rich,rich,x['unresolved']]
        fields=KEYS[:2] if coding=='labels' else KEYS
        return [x[k] for k in fields if k!=drop]
    X=np.array([flags(q) for q in h],float);m=X.mean(0);s=X.std(0).clip(min=.15)
    M=(X-m)/s;testx=(np.array(flags(test))-m)/s
    y=v(h,target)-v(h,base)
    denom=max(.1,test['fv63']) if scale else 1.
    if scale:y/=v(h,'fv63').clip(min=.10)
    w=np.ones(len(h))
    if style=='issuer':
        c=Counter(q['ticker'] for q in h);w=np.array([1/c[q['ticker']] for q in h])
    elif style=='decay':
        d=datetime.fromisoformat(test['filed'])
        w=np.array([.5**((d-datetime.fromisoformat(q['filed'])).days/365.25) for q in h])
    elif style=='clipped':
        m1=np.median(y);half=2.5*1.4826*np.median(abs(y-m1));y=np.clip(y,m1-half,m1+half)
    H=np.eye(X.shape[1])*penalty
    for _ in range(6 if style=='huber' else 1):
        w=w/w.mean()
        b=np.linalg.solve(M.T@(w[:,None]*M)+H,M.T@(w*y))
        if style=='huber':
            err=y-M@b;d=max(1e-6,1.345*1.4826*np.median(abs(err-np.median(err))))
            w=np.minimum(1,d/np.maximum(1e-8,abs(err)))
    result=test[base]+denom*(testx@b)
    return max(.001,result) if target=='medium' else result

def gate(r,rule):
    if rule=='always':return 1.
    if rule=='linear':return np.clip((25-r['vix'])/10,0,1)
    if rule=='inverse':return int(r['vix']>=20)
    return int(r['vix']<int(rule))

def frozen(hist,cases,out,p):
    stored={(x['case'],x['task']):x for x in read(p/'post_presentation/volatility_review/output/predictions.csv') if x['mode']=='rolling'}
    held={x['case']:x for x in read(p/'post_presentation/volatility_review/output/conditional_rows.csv') if x['training']=='rolling' and x['rule']=='lt20'}
    checks=[];timing=[]
    for r in hist+cases:
        if r['old'] and r['case'] not in held:continue
        for target,base,k,stop in [('short','price','s','end_short'),('medium','mprice','m','end_main')]:
            kwargs=dict(base=base,target=target)
            r[k+'_evidence']=predict_adjust(hist,r,**kwargs)
            r[k+'_labels']=predict_adjust(hist,r,**kwargs,coding='labels')
            if target=='short':r['conditional']=r['s_evidence'] if r['vix']<20 else r['price']
            if r['old']:
                prior=stored[r['case'],target]
                for a,b in [(base,'incumbent'),(k+'_evidence','incumbent_events'),(k+'_labels','incumbent_labels'),(target,'actual')]:
                    checks.append(abs(r[a]-float(prior[b])))
                if k=='s':checks.append(abs(r['conditional']-float(held[r['case']]['proposed'])))
            else:
                dates=[q[stop] for q in hist if q[stop]<r['filed']]
                timing.append(dict(case=r['case'],task=target,eligible=len(dates),latest=max(dates),origin=r['filed'],extension_in_train=0))
                need(max(dates)<r['filed'])
    need(len(checks)==441 and max(checks)<1e-9)
    write(out/'training_dates.csv',timing)
    return dict(n_predictions_and_targets=len(checks),max_error=max(checks))

def metrics(r,pred,base='price',target='short'):
    y=v(r,target);a=v(r,base);b=v(r,pred)
    ref=np.zeros(len(y)) if target=='short' else v(r,'fv63')
    loss=100*abs(b-y);orig=100*abs(a-y);diff=orig-loss
    return dict(n=len(r),price_mae=orig.mean(),mae=loss.mean(),gain=diff.mean(),pct=100*diff.mean()/orig.mean(),
            wins=int((diff>1e-9).sum()),losses=int((diff< -1e-9).sum()),ties=int((abs(diff)<=1e-9).sum()),
            rmse=math.sqrt(np.mean(loss**2)),r2=1-np.sum((y-b)**2)/np.sum((y-ref)**2) if np.sum((y-ref)**2)>0 else '')
def sensitivity(h,c,out):
    variants=[]
    for r in c:
        for rule in ['16','18','20','22','24','linear','inverse','always']:
            r['gate_'+rule]=r['price']+gate(r,rule)*(r['s_evidence']-r['price'])
        for key,opt in [('penalty20',dict(penalty=20)),('penalty240',dict(penalty=240)),
                        ('no_amount',dict(drop='amount')),('no_financial',dict(drop='fin')),
                        ('no_adverse',dict(drop='adverse')),('no_own_issuer',dict(exclude=r['ticker'])),
                        ('verdict_only',dict(coding='labels')),('sequential',{})]:
            old=h if key!='sequential' else h+[x for x in c if x['issuer_fy']==2026 and x['end_short'] and x['end_short']<r['filed']]
            r[key]=predict_adjust(old,r,**opt) if r['vix']<20 else r['price']
        r['abstain']=predict_adjust(h,dict(r,yes=0,unresolved=1,amount=0,fin=0,adverse=0)) if r['vix']<20 else r['price']
    g=[r for r in c if r['issuer_fy']==2026 and r['end_short']]
    methods=['gate_'+name for name in ['16','18','20','22','24','linear','inverse','always']]+['penalty20','penalty240','no_amount','no_financial','no_adverse','no_own_issuer','verdict_only','sequential']
    for k in methods:variants.append(dict(test=k,**metrics(g,k)))
    for q in g:
        variants.append(dict(test='omit_'+q['ticker'],**metrics([r for r in g if r!=q],'conditional')))
        t=[dict(r,proposed=r['abstain'] if r==q else r['conditional']) for r in g]
        variants.append(dict(test='review_'+q['ticker'],**metrics(t,'proposed')))
    write(out/'sensitivity.csv',variants)
    write(out/'sensitivity_predictions.csv',[{k:r[k] for k in ['ticker','short','price','conditional','abstain',*methods]} for r in g])
    # Cluster on overlapping calendar windows. The sign exercise is descriptive with so few clusters.
    groups=[]
    for r in sorted(g,key=lambda x:x['start_short']):
        if not groups or r['start_short']>max(x['end_short'] for x in groups[-1]):groups.append([])
        groups[-1].append(r)
    blocks=[]
    for cluster in groups:
        for rule,part in [('inside',cluster),('without',[x for x in g if x not in cluster])]:
            if part:blocks.append(dict(block=' '.join(x['ticker'] for x in cluster),sample=rule,**metrics(part,'conditional')))
    write(out/'time_blocks.csv',blocks)
    dif=100*(abs(v(g,'short')-v(g,'price'))-abs(v(g,'short')-v(g,'conditional')))
    nonzero=dif[abs(dif)>1e-9]
    null=np.array(list(product([-1,1],repeat=len(nonzero))))@nonzero
    rng=np.random.default_rng(20261213)
    ci=np.quantile(dif[rng.integers(len(g),size=(20000,len(g)))].mean(axis=1),[.025,.975])
    return dict(filings=len(g),adjusted=sum(r['vix']<20 for r in g),overlap_groups=len(groups),
        issuer_low=ci[0],issuer_high=ci[1],paired_signflip=np.mean(abs(null)>=abs(nonzero.sum())-1e-10))
def score(h,c,out):
    cohorts=[]
    for t,end,base,methods in [('short','end_short','price',['reference','price','s_labels','s_evidence','conditional']),
                               ('medium','end_main','mprice',['mref','mprice','m_labels','m_evidence'])]:
        last_file=max(x['filed'] for x in h);last_end=max(x[end] for x in h)
        recent=[r for r in h if r['filed']>='2025-01-01']
        available=[r for r in c if r[end]]
        fy=[r for r in available if r['issuer_fy']==2026]
        for k,group in [('original_49',recent),('FY2026',fy),('filed_after_old_last_filing',[r for r in fy if r['filed']>last_file]),
                         ('filed_after_old_last_target',[r for r in fy if r['filed']>last_end]),('all_next_including_HD',available),
                         ('FY2026_low_vix',[r for r in fy if r['vix']<20]),('FY2026_high_vix',[r for r in fy if r['vix']>=20])]:
            if group:
                for q in methods:cohorts.append(dict(task=t,sample=k,method=q,**metrics(group,q,base,t)))
    write(out/'scores.csv',cohorts)
    show=[]
    for r in c:
        obs={k:r[k] for k in ['ticker','issuer_fy','filed','vix','label','short','reference','price','s_labels','s_evidence','conditional','end_short','medium','mref','mprice','m_labels','m_evidence','end_main']}
        def gain(k,b,t):
            return 100*(abs(r[b]-r[t])-abs(r[k]-r[t])) if r[t]!='' else ''
        obs.update(short_gain_pp=gain('conditional','price','short'),medium_gain_pp=gain('m_evidence','mprice','medium'))
        show.append(obs)
    write(out/'case_forecasts.csv',show)
    return cohorts

