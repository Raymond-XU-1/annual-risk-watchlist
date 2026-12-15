"""Matched, date-aware diagnostics. Positive gain always means less loss."""
from data import *
from itertools import product,combinations
from statistics import mean
GROUPS={'Dow':('Dow',),'FY26':('FY26',),'Feb':('Feb',),'Offcycle':('Offcycle',),'External':('Feb','Offcycle'),
        'Events':('Dow','FY26','Feb','Offcycle'),'History':('History',),'Text':('Dow','FY26','Feb','Offcycle','History')}
TESTS={'timing':('filed_model','vix_model'),'same_date':('rolling','vix_model'),'event':('vix_model','events'),'increment':('text','text_events')}
EXTRA={'market_index':('multiscale','vix_model'),'vs_ewma':('ewma','vix_model'),'vs_published':('published_price','vix_model'),
       'vs_blend':('published_blend','vix_model'),'plain_text':('vix_model','text'),'all_text':('vix_model','text_events'),
       'filing_event':('filed_model','filed_events'),'filing_text':('filed_model','filed_text'),
       'published_event':('published_price','old_events'),'published_rolling':('rolling','old_rolling_events'),
       'published_timing':('filed_blend','published_blend'),'filed_vs_rolling':('filed_rolling','filed_model'),
       **{m:('vix_model',m) for m in ('stage','labels','other_issuer','embargo','strong','half','additive')}}
def block_id(z):
    nums=[-1]*len(z);stop='';n=-1
    for j,r in sorted(enumerate(z),key=lambda q:q[1]['start']):
        if r['start']>stop:n+=1
        nums[j]=n;stop=max(stop,r['end'])
    return nums
def fold(z,k):
    return np.unique([r[k] for r in z],return_inverse=True)[1]
def stat(a,b,y):
    u,v=abs(a-y),abs(b-y);delta=u-v
    def ql(r):
        t=(y/r)**2;return t-np.log(t)-1
    qa,qb=ql(a),ql(b);pa=np.maximum(y-a,0);pb=np.maximum(y-b,0)
    def gain(x,t):return 100*(1-t.mean()/x.mean())
    return dict(n=len(y),baseline_mae=100*u.mean(),model_mae=100*v.mean(),saved_pp=100*delta.mean(),
        mae_gain=gain(u,v),wins=int(sum(delta>1e-10)),ties=int(sum(np.abs(delta)<=1e-10)),
        base_rmse=100*np.sqrt(np.mean(u*u)),model_rmse=100*np.sqrt(np.mean(v*v)),squared_skill=gain(u*u,v*v)/100,
        base_qlike=qa.mean(),model_qlike=qb.mean(),qlike_gain=gain(qa,qb),
        under_base=100*pa.mean(),under_model=100*pb.mean(),two_cost_gain=gain(u+pa,v+pb),worst_miss_gain=100*(max(pa)-max(pb)),
        median_saved_pp=100*np.median(delta))
def detail(z,a,b,y,shock,rng,bootstrap):
    u,v=abs(a-y),abs(b-y);d=u-v
    info={}
    for label,key in [('firm','ticker'),('month','month'),('block','block')]:
        ix=fold(z,key);m=max(ix)+1
        left=np.bincount(ix,weights=u);right=np.bincount(ix,weights=v)
        count=np.bincount(ix);diff=(left-right)*100
        info[label+'s']=int(m)
        info[label+'_weighted']=100*(1-(right/count).sum()/(left/count).sum())
        if m>1:
            loo=100*(1-(v.sum()-right)/(u.sum()-left))
            for k,f in [('min',np.argmin),('max',np.argmax)]:
                i=f(loo);info[label+'_'+k]=loo[i]
                info[label+'_'+k+'_drop']=z[np.where(ix==i)[0][0]][key]
        else:
            for s in ('_min','_min_drop','_max','_max_drop'):info[label+s]=''
        if label!='month':
            l,h='',''
            if m>1 and bootstrap:
                j=rng.integers(0,m,(5000,m))
                l,h=np.quantile(diff[j].sum(axis=1)/count[j].sum(axis=1),(.025,.975))
            info[label+'_lo']=l;info[label+'_hi']=h
        if label=='block':
            if m<=15:
                sx=np.asarray(list(product([-1,1],repeat=m)))
                p=np.mean(abs(sx@diff)>=abs(diff.sum())-1e-10)
            else:
                sx=rng.choice([-1,1],(50000,m))
                p=(1+sum(abs(sx@diff)>=abs(diff.sum())-1e-10))/(len(sx)+1)
            info['block_flip']=float(p)
    mask=np.array([not x['start']<=shock<=x['end'] for x in z])
    info.update(shock=shock,removed=int(sum(~mask)),outside_shock=100*(1-v[mask].sum()/u[mask].sum()) if sum(mask)>0 else '')
    return info
def hold(z,name,cohort):
    return [dict(v) for v in z if v['task']==name and v['cohort'] in GROUPS[cohort]]
def latest(book):
    filed={(r['case'],r['task']):r for r in book if r['origin']=='later'}
    out=[]
    for r in book:
        if r['origin']!='refresh':continue
        q=filed[r['case'],r['task']]
        assert r['actual']==q['actual'] and r['start']==q['start'] and q['asof']<r['asof']
        out.append(dict(r,filed_model=q['vix_model'],filed_text=q['text'],filed_events=q['events'],
                        filed_blend=q['published_blend'],filed_rolling=q['rolling'],month=r['filed'][:7]))
    return out
def paired(data,book,design,out):
    rng=np.random.default_rng(20261213);merged=latest(book)
    tests=[];grid=[];shuffles=[];rows_all=[]
    stocks={r['case']:r for r in data}
    for task in ['total','down']:
        for group in GROUPS:
            sub=hold(merged,task,group);blocks=block_id(sub)
            moves=defaultdict(list)
            for r,l in zip(sub,blocks):
                r['block']=l;c=stocks[r['case']]
                for d,m in zip(c['days'],c['post'][1,21:]):moves[d].append(abs(m))
            shock=max(moves,key=lambda d:np.median(moves[d]))
            def vec(k):return np.array([r[k] for r in sub],float)
            y=vec('actual')
            for name,(a,b) in {**TESTS,**EXTRA}.items():
                if any(r[a]=='' or r[b]=='' for r in sub):continue
                prim=(name in TESTS and group=='External')
                snap=dict(task=task,sample=group,test=name,ref=a,model=b,
                      **stat(vec(a),vec(b),y),**detail(sub,vec(a),vec(b),y,shock,rng,name in TESTS or name in ('plain_text','published_timing')))
                rows_all.append(snap)
                if prim:tests.append(snap.copy())
            if group in ('History','Text'):continue
            ix=fold(sub,'month');n=len(sub);actual=abs(y-vec('events')).mean()
            w,mu,x=map(np.array,zip(*[design[task,'refresh',r['case']] for r in sub]))
            possible=vec('vix_model')[:,None]*np.exp(w@x.T-np.sum(w*mu,axis=1)[:,None])
            assert np.max(abs(np.diag(possible)-vec('events')))<1e-9
            for kind in ['month','month_and_label']:
                keys=defaultdict(list)
                for j,r in enumerate(sub):keys[r['month'],r['decision'] if kind!='month' else ''].append(j)
                J=np.tile(np.arange(n),(5000,1));active=0
                for ids in keys.values():
                    if len(np.unique(x[ids],axis=0))>1:
                        J[:,ids]=np.array(ids)[rng.random((len(J),len(ids))).argsort(axis=1)]
                        active+=len(ids)
                null=abs(y[None,:]-possible[np.arange(n),J]).mean(axis=1)
                shuffles.append(dict(task=task,sample=group,strata=kind,n=n,movable=active,actual_mae=100*actual,
                    mean_shuffled=100*null.mean(),as_good_or_better=(1+sum(null<=actual+1e-11))/5001 if active else ''))
    assert len(tests)==8
    m=0.
    for j,s in enumerate(sorted(tests,key=lambda r:r['block_flip'])):
        m=max(m,min(1,(len(tests)-j)*s['block_flip']));s['holm8']=m
    for f,q in [('paired',rows_all),('external_eight',tests),('placebos',shuffles)]:write(out/(f+'.csv'),q)
    return rows_all,tests,shuffles

