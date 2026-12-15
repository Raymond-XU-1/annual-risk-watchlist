"""Second implementation. Rebuild the archived feature matrix from daily prices, then use augmented least squares."""
from pathlib import Path
from functools import lru_cache
from statistics import stdev
from math import log,sqrt,pi,exp
from bisect import bisect_left,bisect_right
import csv
import numpy as np

def read(file):
    with Path(file).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def columns(data,names):
    return np.array([[float(r[k]) for k in names] for r in data])

def clip(v,multiple):
    a=np.median(v)
    b=multiple*1.4826*np.median(abs(v-a))
    return np.clip(v,a-b,a+b)

def raw(project,rows):
    folder=project/'research/local_inputs'
    calendar=[r['date'] for r in read(folder/'sessions.csv')]
    assert calendar==sorted(set(calendar))
    @lru_cache(None)
    def prices(name):
        r=read(folder/name)
        series={z['date']:float(z['adjusted_close']) for z in r}
        assert len(series)==len(r) and min(series.values())>0
        return series
    def returns(file,days):
        s=prices(file)
        return np.array([log(s[b]/s[a]) for a,b in zip(days,days[1:])])
    def vol(v):return np.std(v,ddof=1)*sqrt(252)
    errors=[]
    for r in rows:
        when=r['filed']
        a,b=bisect_left(calendar,when),bisect_right(calendar,when)
        assert (r['last_pre'],r['end_short'],r['start_long'],r['end_main'])==(calendar[a-1],calendar[b+20],calendar[b+21],calendar[b+62])
        n=64 if int(r['fallback']) else 253
        before=calendar[a-n:a]
        after=calendar[b-1:b+63]
        assert len(after)==64 and before[-1]<when<after[1]
        z={};past={}
        for tag,file,name in [('f',r['source'],'stock21'),('m','SPY.csv','spy21')]:
            v=returns(file,before)
            if n==64:v=np.concatenate([v]*4)
            past[tag]=v
            obs=returns(file,after)
            if tag=='f':z['medium']=stdev(obs[21:])*sqrt(252)
            z[name]=stdev(obs[:21])*sqrt(252)
            z[tag+'_end5']=vol(obs[16:21])
            z[tag+'_post_return']=sum(obs[:21])
            for d in [5,21,63,252]:z[tag+'v'+str(d)]=vol(v[-d:])
            for d in [63,126]:z[tag+'win'+str(d)]=vol(clip(v[-d:],2.5))
            z[tag+'med252']=np.median([vol(block) for block in np.split(v,12)])
            z[tag+'abs63']=sum(abs(v[-63:]))/63*sqrt(pi*126)
            z[tag+'bipower']=sqrt(pi*126*sum(abs(i*j) for i,j in zip(v[-63:-1],v[-62:]))/62)
            z[tag+'drop63']=vol(np.delete(v[-63:],np.argmax(abs(v[-63:]))))
            z[tag+'jump']=max(abs(v[-21:]))
            for d in [21,63]:z[tag+'ret'+str(d)]=sum(v[-d:])
        for d in [63,252]:
            m=past['m'][-d:];m=m-m.mean()
            f=past['f'][-d:];f=f-f.mean()
            b=m@f/(m@m)
            z['beta'+str(d)]=b
            z['idio'+str(d)]=vol(f-b*m)
        z['short']=(z['stock21']-z['fv63'])-(z['spy21']-z['mv63'])
        for k,v in z.items():
            e=abs(float(r[k])-v)
            assert e<1e-9,(r['case'],k,r[k],v)
            errors.append(e)
    return {'price_rows':len(rows),'input_and_target_checks':len(errors),'max_raw_error':float(max(errors))}

def solve(x,y,test,pen,minimum):
    center=x.mean(axis=0)
    sd=x.std(axis=0)
    sd=np.maximum(sd,minimum) if minimum else np.where(sd<1e-8,1.,sd)
    z=(x-center)/sd
    dim=z.shape[1]
    matrix=np.vstack([z,sqrt(pen)*np.eye(dim)])
    response=np.r_[y-y.mean(),np.zeros(dim)]
    slopes=np.linalg.lstsq(matrix,response,rcond=None)[0]
    return ((test-center)/sd)@slopes

def fit(project,lab):
    data=project/'post_presentation/decision_study/data'
    rows=read(data/'events.csv')
    grid=read(data/'grid.csv')
    assert (len(rows),len(grid))==(119,1764)
    feat={r['case']:r for r in read(lab/'inputs/features.csv')}
    scores=read(lab/'output/later_predictions.csv')
    picks=read(lab/'output/choices.csv')
    result=raw(project,grid+rows)
    timing=read(lab/'output/price_timing.csv')
    labels={'yes':(1,0),'no':(0,0),'review':(0,1)}
    for x in rows:
        r=feat[x['case']]
        assert (int(r['yes']),int(r['unresolved']))==labels[x['label']]
        assert float(r['fin'])==float(x['anchor'] or 0)
    result['filing_rows']=len(rows)
    compare=[];refits=0
    for task in ['short','medium','update']:
        updated=task=='update'
        field='end_short' if updated else 'filed'
        cutoff='end_short' if task=='short' else 'end_main'
        tor=sorted({v[field] for v in rows})
        when=np.array([r[field] for r in rows])
        end=np.array([r[cutoff] for r in grid])
        target='short' if task=='short' else 'medium'
        prices=grid+rows
        values=lambda k:columns(prices,[k])[:,0]
        def mat(style):
            cols=[]
            for p in ('f','m'):
                a=['v5','v21','v63','v252']
                if style=='all':a+=['win63','med252','drop63','abs63','bipower']
                cols.extend(np.log(values(p+k)) for k in a)
                if style=='all':cols.extend([values(p+'ret21'),values(p+'ret63'),values(p+'jump')/values(p+'v63')])
            if style=='all':cols.extend([values('beta63'),values('beta252'),np.log(values('idio63')),np.log(values('idio252'))])
            if updated:
                cols.extend(np.log(values(s)) for s in ['stock21','spy21','f_end5','m_end5'])
                cols.extend(values(s) for s in ['f_post_return','m_post_return'])
            return np.array(cols).T
        memberships=lambda name:[r['spec'] for r in picks if r['task']==task and r['family']==name]
        bench='all/uniform/transform/ordinary/60/1.0'
        specs=[bench]+(memberships('price') if updated else [])
        y=values('medium')[:len(grid)]
        fall=values('fallback')[len(grid):].astype(bool)
        if task=='short':
            base=(values('fwin126')-values('mwin126')-values('fv63')+values('mv63'))[len(grid):]
            base[fall]=0
        else:
            trained=np.zeros((len(rows),len(specs)))
            matrix={k:mat(k) for k in ['har','all']}
        tt=[r for r in timing if r['target']==task]
        assert {r['origin'] for r in tt}==set(tor)
        for d in tor:
            earlier=end<d
            active=np.where(when==d)[0]
            rec=next(x for x in tt if x['origin']==d)
            assert (max(end[earlier]),sum(earlier),len(active))==(rec['last_end'],int(rec['price_train']),int(rec['observations']))
            if task=='short':continue
            for j,code in enumerate(specs):
                sty,weight,t,method,lam,portion=code.split('/')
                assert (weight,t,portion)==('uniform','transform','1.0')
                Y=np.log(y[earlier])
                if method=='clipped':Y=clip(Y,3)
                X=matrix[sty]
                pred=solve(X[:len(grid)][earlier],Y,X[len(grid)+active],int(lam),0)
                trained[active,j]=np.maximum(.001,np.exp(Y.mean()+pred))
                refits+=1
        if task!='short':
            trained[fall]=values('fv63')[len(grid):][fall,None]
            base=trained[:,0]
        agent=memberships('locked_agent')
        obs=columns(rows,[target])[:,0]
        scale=np.maximum(columns(rows,['fmed252'])[:,0],.04)
        later=[r for r in scores if r['task']==task]
        assert len(later)==49
        for rec in later:
            i=next(j for j,r in enumerate(rows) if r['case']==rec['case'])
            assert (rows[i][field],rows[i][cutoff])==(rec['origin'],rec['outcome_end'])
            known=[j for j,r in enumerate(rows) if r[cutoff]<when[i]]
            assert len(known)>=8
            pred=[]
            for code in agent:
                terms,unit,pen,w=code.split('/')
                x=columns([feat[r['case']] for r in rows],terms.split('+'))
                diff=(obs-base)[known]
                if unit=='relative':diff=diff/scale[known]
                if unit=='bounded':diff=clip(diff,2.5)
                change=solve(x[known],diff,x[i],int(pen),.15)
                guess=base[i]+change*float(w)*(scale[i] if unit=='relative' else 1)
                pred.append(guess if task=='short' else max(0,guess))
                refits+=1
            for k,v in [('actual',obs[i]),('incumbent',base[i]),('locked_agent',np.mean(pred))]+([('price',np.mean(trained[i,1:]))] if updated else []):
                error=abs(float(rec[k])-v)
                assert error<1e-9,(task,k,rec['case'],error)
                compare.append(error)
    return dict(result,independent_fits=refits,training_clock_checks=len(timing),reconciled_values=len(compare),max_refit_error=float(max(compare)))

