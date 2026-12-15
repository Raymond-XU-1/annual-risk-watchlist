"""Walk-forward forecasts. Outcomes are decimal volatilities throughout this module."""
from math import sqrt, log, log1p, exp
from collections import Counter
import numpy as np
import attention
from tableio import START, DATA, typed, write, rank

def basis(x, refresh):
    vec=[]
    for p in ('f','m'):
        vec.extend(log(x[p+n]) for n in ['v5','v21','v63','v252','win63','med252','drop63','abs63','bipower'])
        vec.extend((x[p+'ret21'], x[p+'ret63'], x[p+'jump']/x[p+'v63']))
    vec.extend((x['beta63'],x['beta252'],log(x['idio63']),log(x['idio252'])))
    if refresh:
        vec += [log(x[n]) for n in ('stock21','spy21','f_end5','m_end5')]
        vec += [x['f_post_return'],x['m_post_return']]
    return np.array(vec)

def fit_level(X,y,z):
    center=X.mean(0)
    sd=X.std(0)
    sd[sd<1e-8]=1.
    v=(X-center)/sd
    b=np.linalg.solve(v.T@v+60*np.eye(v.shape[1]),v.T@(y-y.mean()))
    return exp(y.mean()+((z-center)/sd)@b)

def market(rows,grid):
    future=np.array([log(g['medium']) for g in grid])
    ends=np.array([g['end_main'] for g in grid])
    matrices={fresh:np.array([basis(g,fresh) for g in grid]) for fresh in (False,True)}
    for x in rows:
        assert x['last_pre']<x['filed']<x['end_short']<x['start_long']<=x['end_main']
        x['p_short']=x['fwin126']-x['mwin126']-(x['fv63']-x['mv63']) if not x['fallback'] else 0.
        for col,cut,fresh in [('p_medium','filed',False),('refit','end_short',False),('refresh','end_short',True)]:
            mask=ends<x[cut]
            if mask.sum()>=100 and not x['fallback']:
                x[col]=fit_level(matrices[fresh][mask],future[mask],basis(x,fresh))
            else:
                x[col]=sqrt(x['fv63']*x['fmed252']) if not x['fallback'] else x['fv63']
            x[col+'_n']=int(mask.sum())
            x[col+'_last']=max(ends[mask],default='')
        for k in ['short','medium']:
            if x[k+'_bestprice']!='':
                assert abs(x[k+'_bestprice']-x['p_'+k])<1e-10,(x['case'],k,x[k+'_bestprice'],x['p_'+k])
        x['blend']=.5*(x['p_medium']+x['stock21'])
        x['shock']=abs(log(x['stock21']/x['p_medium']))
        x['quarter']=x['filed'][:4]+'Q'+str((int(x['filed'][5:7])+2)//3)

def features(r):
    return [r['score'],r['original'],log1p(r['novelty']*1000),
            int(r['label']=='yes'),float(r['anchor'] or 0),int(r['label']=='review')]

def adjust(train,row,target,price,cols,penalty=80):
    base=row[price]
    if len(train)<8: return base
    a=np.array([features(x) for x in train])[:,cols]
    c=a.mean(0)
    sd=np.maximum(a.std(0),.15)
    hist=(a-c)/sd
    residuals=np.array([r[target]-r[price] for r in train])
    coef=np.linalg.solve(hist.T@hist+penalty*np.eye(len(cols)),hist.T@residuals)
    signal=(np.array(features(row))[cols]-c)/sd
    f=float(base+signal@coef)
    return f if target=='short' else max(0.,f)

def add_models(raw,items):
    """All adjusted forecasts use only observations with ended target windows."""
    for r in raw:
        r.setdefault('take',0)
        assert (r['label']=='review')==(r['event']=='')
    for r in items:
        for h,origin,outcome,pkey in [('short','filed','end_short','p_short'),
                                       ('medium','filed','end_main','p_medium'),
                                       ('update','end_short','end_main','refresh')]:
            target='medium' if h=='update' else h
            hist=[q for q in raw if q[outcome]<r[origin]]
            partial=[q for q in hist if q['take']]
            r[h+'_n']=len(hist)
            r[h+'_last']=max([q[outcome] for q in hist],default='')
            r[h+'_read_n']=len(partial)
            r[h+'_text']=adjust(hist,r,target,pkey,[0,1,2])
            r[h+'_agent']=adjust(hist,r,target,pkey,[0,1,2,3,4,5])
            r[h+'_events']=adjust(hist,r,target,pkey,[3,4,5],20)
            r[h+'_chosen_text']=adjust(partial,r,target,pkey,[0,1,2])
            r[h+'_chosen_agent']=adjust(partial,r,target,pkey,[0,1,2,3,4,5])
            r[h+'_selective']=r[h+'_chosen_agent'] if r['take'] and len(partial)>=8 else r[h+'_text']
            r[h+'_equal']=r[h+'_agent'] if r['take'] else r[h+'_text']
            r[h+'_selected_control']=r[h+'_chosen_text'] if r['take'] and len(partial)>=8 else r[h+'_text']

def alerts(items):
    # Day 21 is the decision clock. Rescale both ingredients against matured month-one records.
    for r in items:
        prev=[x for x in items if x['end_short']<r['end_short']]
        r['alarm']=rank(r['shock'],[x['shock'] for x in prev])
        r['language']=rank(r['score'],[x['score'] for x in prev])
        r['combined']=(r['alarm']+r['language'])/2
    for r in items:
        prev=[x for x in items if x['end_short']<r['end_short']]
        # The two single inputs are ranks. The mixture has a different distribution.
        r['joint']=rank(r['combined'],[x['combined'] for x in prev])
    for part in (True,False):
        batch=attention.order([r for r in items if (r['filed']>=START)==part],field='end_short')
        for signal in ('language','alarm','joint'):
            for reverse in (False,True):
                ordered=attention.order(batch,field='end_short',rev=reverse)
                d=attention.choose(ordered,2,signal)
                tag=signal+('_reverse' if reverse else '')
                for x in ordered:
                    flag=d[x['case']]['read']
                    x['take_'+tag]=flag
                    x['update_'+tag]=x['refresh'] if flag else x['p_medium']
                    x['assisted_'+tag]=x['update_selective'] if flag else x['medium_selective']

def build(out):
    raw=typed(DATA/'events.csv')
    items=attention.make_items(raw)
    logs,summary,blocks=attention.routes(items)
    market(raw,typed(DATA/'grid.csv'))
    add_models(raw,items)
    alerts(items)
    assert len(items)==111 and len({x['ticker'] for x in items})==30
    fields=('case ticker filed quarter last_pre end_short start_long end_main label score original take '
            'p_short short short_text short_agent short_events short_selective short_selected_control short_equal '
            'p_medium medium medium_text medium_agent medium_events medium_selective medium_selected_control medium_equal '
            'stock21 blend refit refresh update_text update_agent update_events update_selective update_selected_control update_equal '
            'fv63 language alarm joint').split()
    fields+=[k for k in items[0] if k.startswith(('take_','assisted_','update_language','update_alarm','update_joint')) or k.endswith(('_n','_last'))]
    assert len(fields)==len(set(fields))
    write(out/'predictions.csv',[{k:r[k] for k in fields} for r in items])
    return items
