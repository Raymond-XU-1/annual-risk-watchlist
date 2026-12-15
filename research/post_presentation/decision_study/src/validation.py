"""Recompute with augmented least squares, independent queue and price checks."""
from pathlib import Path
from statistics import fmean, median, stdev
from math import log, exp, sqrt, log1p
import numpy as np
from collections import Counter
from functools import lru_cache
from tableio import read, typed, index, DATA, START, PRE, UPDATE
import csv, json, hashlib

def run(out,archive=None):
    rows=typed(DATA/'events.csv')
    grid=typed(DATA/'grid.csv')
    obs=index(rows)
    preds=read(out/'predictions.csv')
    scored=index(preds)
    errors=Counter(); count=Counter()
    def check(a,b,tag):
        d=abs(float(a)-float(b))
        assert d<1e-9,(tag,a,b)
        errors[tag]=max(errors[tag],d)
        count[tag]+=1
    assert len(preds)==111 and len(obs)==119 and len(grid)==1764
    if archive:
        root=archive/'research/local_inputs'
        dates=[x['date'] for x in read(root/'sessions.csv')]
        @lru_cache(None)
        def prices(name):
            assert Path(name).name==name
            return {a['date']:float(a['adjusted_close']) for a in read(root/name)}
        for r in rows+grid:
            start=dates.index(r['end_short'])-20
            assert dates[start-1]<=r['filed']<dates[start]
            assert dates[start+21]==r['start_long'] and dates[start+62]==r['end_main']
            for prefix,source,key in [('f',r['source'],'stock21'),('m','SPY.csv','spy21')]:
                quotes=prices(source)
                seq=[log(quotes[x]) for x in dates[start-1:start+63]]
                ret=np.diff(seq).tolist()
                check(r[key],stdev(ret[:21])*sqrt(252),'first_month')
                check(r[prefix+'_end5'],stdev(ret[16:21])*sqrt(252),'last_five')
                check(r[prefix+'_post_return'],seq[21]-seq[0],'return')
                if prefix=='f':
                    check(r['medium'],stdev(ret[21:])*sqrt(252),'days_22_63')
                if not r['fallback']:
                    j=dates.index(r['last_pre'])
                    assert dates[j]<r['filed']<=dates[j+1]
                    past=np.diff([log(quotes[x]) for x in dates[j-126:j+1]]).tolist()
                    c=median(past); w=2.5*1.4826*median(abs(v-c) for v in past)
                    check(r[prefix+'win126'],stdev(max(c-w,min(c+w,v)) for v in past)*sqrt(252),'clipped_pre')
            check(r['short'],r['stock21']-r['spy21']-r['fv63']+r['mv63'],'short')
    def alt(x,fresh):
        a=[]
        for name in PRE:
            if name.endswith('jump'): a.append(x[name]/x[name[0]+'v63'])
            elif 'ret' in name or name.startswith('beta'): a.append(x[name])
            else:a.append(log(x[name]))
        if fresh:a.extend([log(x[k]) if j<4 else x[k] for j,k in enumerate(UPDATE)])
        return a
    def solve(a,b,v,pen,level):
        center=a.mean(0);s=a.std(0)
        if level:s[s<1e-8]=1.
        else:s=np.maximum(.15,s)
        x=(a-center)/s
        z=(np.array(v)-center)/s
        y0=b.mean() if level else 0.
        aug=np.vstack([x,np.eye(x.shape[1])*sqrt(pen)])
        y=np.r_[b-y0,np.zeros(x.shape[1])]
        return y0+np.linalg.lstsq(aug,y,rcond=None)[0]@z
    xbank=[np.array([alt(g,t) for g in grid]) for t in (False,True)]
    bank_y=np.array([log(g['medium']) for g in grid])
    for r in rows:
        past=[v for v in rows if v['filed']<r['filed']]
        def pct(k):
            if not past:return .5
            return fmean(1 if v[k]<r[k] else .5 if v[k]==r[k] else 0 for v in past)
        r['rank']=sum(pct(k)/8 for k in ('assertions','consequence','money','conditional_link'))+sum(pct(k)/6 for k in ('top','mass','density'))
        r['old']=(pct('t')+pct('realized_w'))/2
        r['volume_rank']=pct('changed')
        r['price']=r['fv63']
        r['score']=float(r['old_independent_text']) if past and r['old_independent_text']!='' else r['rank']
        r['original']=r['old']
        r['p_short']=r['fwin126']-r['fv63']-r['mwin126']+r['mv63'] if not r['fallback'] else 0.
        p=scored.get(r['case'])
        assert bool(p)==(len(past)>=8)
        if p:
            check(p['score'],r['rank'],'rank')
            check(p['p_short'],r['p_short'],'short_base')
        for name,cut,updated in [('p_medium','filed',False),('refit','end_short',False),('refresh','end_short',True)]:
            ids=[i for i,g in enumerate(grid) if g['end_main']<r[cut]]
            if r['fallback']:estimate=r['fv63']
            elif len(ids)<100:estimate=sqrt(r['fv63']*r['fmed252'])
            else:estimate=exp(solve(xbank[int(updated)][ids],bank_y[ids],alt(r,updated),60,True))
            r[name]=estimate
            if p:
                assert int(p[name+'_n'])==len(ids)
                assert p[name+'_last']==max((grid[i]['end_main'] for i in ids),default='')<r[cut]
                check(p[name],estimate,'level_refit')
    def features(r):
        return [r['rank'],r['old'],log1p(1000*r['novelty']),int(r['label']=='yes'),float(r['anchor'] or 0),int(r['label']=='review')]
    selected={x['case'] for x in preds if int(x['take'])}
    for p in preds:
        r=obs[p['case']]
        for h,t,cut,finish,pk in [('short','short','filed','end_short','p_short'),('medium','medium','filed','end_main','p_medium'),('update','medium','end_short','end_main','refresh')]:
            past=[v for v in rows if v[finish]<r[cut]]
            sub=[v for v in past if v['case'] in selected]
            assert len(past)==int(p[h+'_n']) and len(sub)==int(p[h+'_read_n'])
            assert p[h+'_last']==max((v[finish] for v in past),default='')<r[cut]
            for var,cols,pen in [('text',slice(0,3),80),('events',slice(3,6),20),('agent',slice(0,6),80),
                                 ('selective',slice(0,6),80),('selected_control',slice(0,3),80),('equal',slice(0,6),80)]:
                pool=past
                if var in ('selective','selected_control'):
                    if r['case'] in selected and len(sub)>=8:pool=sub
                    else:cols=slice(0,3)
                if var=='equal' and r['case'] not in selected:cols=slice(0,3)
                val=r[pk]
                if len(pool)>=8:
                    a=np.array([features(v)[cols] for v in pool])
                    b=np.array([v[t]-v[pk] for v in pool])
                    val+=solve(a,b,features(r)[cols],pen,False)
                check(p[h+'_'+var],val if h=='short' else max(0,val),'residual_refit')
    for x in read(out/'performance.csv'):
        h=x['target'];k=x['model'];s=x['sample']
        group=[v for v in preds if s=='all' or (s=='later' and v['filed']>=START) or (s=='development' and v['filed']<START)
             or (s=='previous_matched' and obs[v['case']][h+'_old']!='') or v['filed'].startswith(s.removeprefix('partial_'))]
        assert len(group)==int(x['n'])
        err=[float(v[h])-float(v[k]) for v in group]
        ss=sum((float(v[h])-(float(v['fv63']) if h=='medium' else 0))**2 for v in group)
        check(x['mae'],100*fmean(map(abs,err)),'metrics')
        check(x['rmse'],100*sqrt(fmean(a*a for a in err)),'metrics')
        check(x['r2'],1-sum(a*a for a in err)/ss,'metrics')
    ledger=read(out/'dispatch.csv')
    late=[x for x in rows if x['filed']>=START]
    assert len(late)==49 and len({a['ticker'] for a in late})==30
    from datetime import date,timedelta
    for tag in read(out/'queue.csv'):
        if tag['judge']!='label':continue
        mode=tag['policy'];m=tag['method'];q=int(tag['quota_per_5'])
        actual={x['case']:x['selected_on'] for x in ledger if x['policy']==mode and x['method']==m and int(x['quota_per_5'])==q and x['read']=='1'}
        got={}
        first=date.fromisoformat(late[0]['filed']);end=date.fromisoformat(late[-1]['filed'])+timedelta(days=7)
        d=first
        # Independently step one calendar day at a time, with strict availability and no future labels.
        while d<=end:
            good=[x for x in late if x['filed']<=str(d)]
            decision=(d.weekday()==4 if mode=='friday' else any(x['filed']==str(d) for x in late))
            if decision:
                new=int(len(good)*q/5+.5)-len(got)
                pool=[x for x in good if x['case'] not in got and (mode!='week_expiry' or (d-date.fromisoformat(x['filed'])).days<=7)]
                for x in sorted(pool,key=lambda x:(0 if m=='fifo' else -x[m],x['filed'],x['case']))[:new]:
                    got[x['case']]=str(d)
            d+=timedelta(days=1)
        assert got==actual and sum(obs[k]['label']=='yes' for k in got)==int(tag['yes'])
        count['queue_policies']+=1
    for row in read(out/'updates.csv'):
        if row['blocks']=='complete':assert int(row['updated'])*5==int(row['n'])*2
    result=dict(status='PASS',checks=dict(count),max_abs_diff=dict(errors),price_archive=bool(archive))
    print('Independent checks passed',dict(count),'maximum numerical difference',max(errors.values()))
    return result
