"""Selection of pre-defined filing rank blends. Use dated arrivals, never score against future filings."""
import numpy as np
from itertools import combinations_with_replacement
from collections import Counter
from datetime import date
from itertools import groupby
from read_pairs import dump
from contest import CUT

def schedule(part,scores,cap=2,expiry=7):
    # Entries are row numbers. Same-day arrivals compete together.
    done={};waiting=[];seen=0
    for today,arrivals in groupby(range(len(part)),key=lambda j:part[j]['day']):
        here=list(arrivals)
        waiting.extend(here);seen+=len(here)
        if expiry is not None:
            waiting=[i for i in waiting if today-part[i]['day']<=expiry]
        waiting.sort(key=lambda i:(-scores[i],part[i]['filed'],part[i]['case']))
        count=(seen*cap+2)//5-len(done)
        assert count>=0
        for i in waiting[:count]:done[i]=today-part[i]['day']
        waiting=waiting[count:]
    return done

def auc(part,scores,kind):
    y=[scores[i] for i,x in enumerate(part) if x[kind]=='yes']
    n=[scores[i] for i,x in enumerate(part) if x[kind]=='no']
    if not y or not n:return float('nan')
    d=np.subtract.outer(y,n)
    return np.mean((d>1.e-12)+0.5*(abs(d)<=1.e-12))

def summarize(part,scores,done,kind):
    y=sum(r[kind]=='yes' for r in part)
    hits=sum(part[j][kind]=='yes' for j in done)
    return dict(filings=len(part),slots=len(done),firms=len(set(part[j]['ticker'] for j in done)),yes_in_pool=y,
                found=hits,review=sum(part[j][kind]=='review' for j in done),precision=hits/len(done),recall=hits/y,
                median_wait=np.median(list(done.values())),max_wait=max(done.values()),auc_definite=auc(part,scores,kind))

def run(rows,out):
    from tableio import rank
    from desk import dispatch
    keep=[];design=[]
    for r in rows:
        hist=[v for v in rows if v['filed']<r['filed']]
        if len(hist)<8:continue
        rk=lambda name:rank(r[name],[v[name] for v in hist])
        def avg(*names):return np.mean([rk(k) for k in names])
        vs=dict(count=rk('changed'),share=avg('ratio','new_words'),outcome=avg('assertions','consequence'),
            money=rk('money'),link=rk('conditional_link'),intensity=avg('mass','top','density'),early=rk('early'),order=rk('order'))
        assert abs((.5*vs['outcome']+.25*vs['money']+.25*vs['link']+vs['intensity'])/2-r['score'])<1e-10
        design.append(vs);keep.append(dict(r,day=date.fromisoformat(r['filed']).toordinal()))
    first=[x for x in keep if x['filed']<CUT];later=keep[len(first):]
    assert len(first)==62 and len(later)==49
    pool={}
    for ks in combinations_with_replacement(design[0],4):
        pool['+'.join(ks)]=np.array([round(sum(v[f] for f in ks)/4,12) for v in design])
    # Equal-reading-cost choices ranked on development hits, then definite-only AUC.
    book=[]
    for name,v in pool.items():
        earlier=v[:len(first)];act=schedule(first,earlier)
        stat=summarize(first,earlier,act,'first')
        book.append(dict(rule=name,early_hits=stat['found'],early_slots=stat['slots'],early_auc=stat['auc_definite']))
    book.sort(key=lambda s:(-s['early_hits'],-s['early_auc'],s['rule']))
    chosen=[x['rule'] for x in book[:5]]
    blend=np.mean([pool[k] for k in chosen],axis=0)
    n=len(first)
    for row in book:
        late=pool[row['rule']][n:]
        stat=summarize(later,late,schedule(later,late),'first')
        row.update(selected=int(row['rule'] in chosen),later_hits=stat['found'],later_slots=stat['slots'],later_auc=stat['auc_definite'])
    dump(out/'queue_search.csv',book)
    rules={tag:np.array([v[k] for v in later]) for tag,k in [('price','fv63'),('sentences','volume'),('score','score')]}
    rules.update(blend=blend[n:],single=pool[chosen[0]][n:])
    scores=[];detail=[];omit=[];prefix=0
    for rule,z in rules.items():
        for cap in [1,2,3]:
            for expiry in [0,3,7,14,None]:
                act=schedule(later,z,cap,expiry)
                for judge in ['first','second','third']:
                    scores.append(dict(rule=rule,judge=judge,quota_per_5=cap,max_days=expiry if expiry!=None else 'open',
                          **summarize(later,z,act,judge)))
                if (cap,expiry)!=(2,7):continue
                alt=dispatch([dict(row,val=v) for row,v in zip(later,z)],'val',2,'week_expiry')
                assert {later[i]['case']:wait for i,wait in act.items()}=={k:v[1] for k,v in alt.items()}
                for i,x in enumerate(later):
                    detail.append(dict(rule=rule,case=x['case'],filed=x['filed'],score=z[i],selected=int(i in act),
                        wait=act.get(i,''),label=x['first'],second=x['second'],third=x['third']))
                    if i+1==len(later) or x['filed']!=later[i+1]['filed']:
                        got=schedule(later[:i+1],z[:i+1])
                        assert got=={j:d for j,d in act.items() if later[j]['day']+d<=x['day']}
                        prefix+=1
                for field in ['ticker','quarter']:
                    for key in sorted(set(x[field] for x in later)):
                        ix=[j for j,r in enumerate(later) if r[field]!=key]
                        sub=[later[j] for j in ix]
                        omit.append(dict(rule=rule,unit=field,removed=key,
                                    **summarize(sub,z[ix],schedule(sub,z[ix]),'first')))
    dump(out/'queue_cases.csv',detail);dump(out/'queue_performance.csv',scores);dump(out/'queue_omissions.csv',omit)
    return dict(rules=len(book),policies=len(scores)//3,earlier=len(first),later=len(later),prefix_checks=prefix)

