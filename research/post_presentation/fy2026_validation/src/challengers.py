"""Select on old inputs only. The new labels and returns are absent from this search."""
from models import *
BASES=['price','blend63','blend252']
OPTIONS=list(product(['ordinary','clipped','huber','issuer','decay'],[20,80,240],[False,True],['all','grouped']))
GATES=['always','20','linear']
def run_one(h,r,base,style,penalty,scaling,coding):
    return predict_adjust(h,r,base=base,style=style,penalty=penalty,scale=scaling,coding=coding)-r[base]
def model_grid(h,rows,base):
    out=[]
    for style,penalty,scaling,coding in OPTIONS:
        adjustments=np.array([run_one(h,r,base,style,penalty,scaling,coding) for r in rows])
        for rule in GATES:
            pred=v(rows,base)+adjustments*np.array([gate(r,rule) for r in rows])
            name=base+'_'+style+'_'+str(penalty)+'_'+str(int(scaling))+'_'+coding+'_'+rule
            out.append((name,pred))
    return out
def history(h,out):
    need(len(h)==119 and all(x['old'] for x in h))
    train=[r for r in h if r['filed'][:4] in ['2023','2024','2025','2026'] and
           sum(1 for a in h if a['end_short']<r['filed'])>=8]
    years=np.array([r['filed'][:4] for r in train])
    masks=[years==y for y in ['2023','2024','2025','2026']]
    need(all(sum(m)>0 for m in masks))
    results=[];choices=[]
    for base in BASES:
        y=v(train,'short');b=v(train,base)
        ref=100*abs(y-b)
        def evaluate(nm,pred):
            loss=100*abs(y-pred)
            gains=[np.mean((ref-loss)[m]) for m in masks]
            return dict(base=base,name=nm,n=len(train),pooled_mae=loss.mean(),year_balanced_mae=np.mean([loss[m].mean() for m in masks]),
                minimum_gain=min(gains),mean_gain=np.mean(gains),**{'gain_'+str(k):x for k,x in zip(range(2023,2027),gains)})
        candidates=model_grid(h,train,base)
        base_score=evaluate(base,b)
        test=[evaluate(name,pred) for name,pred in candidates]
        average=evaluate('equal_'+base,np.mean([pred for _,pred in candidates],axis=0))
        best=max(test,key=lambda x:(x['minimum_gain'],x['mean_gain']))
        choices.append(dict(base=base,year_balanced_mae=base_score['year_balanced_mae'],best_nonzero=best['name'],
             selected=best['name'] if best['minimum_gain']>0 else base,worst_year_gain=best['minimum_gain']))
        results.extend([base_score,average]+test)
    price=min(choices,key=lambda x:x['year_balanced_mae'])['base']
    for x in choices:x['preferred_price']=int(x['base']==price)
    write(out/'historical_search.csv',results);write(out/'model_selection.csv',choices)
    return choices
def external(h,c,choices,out):
    sample=[r for r in c if r['issuer_fy']==2026 and r['end_short']]
    results=[];details=[]
    for choice in choices:
        base=choice['base']
        options=dict(model_grid(h,sample,base))
        near=options[choice['best_nonzero']]
        avg=np.mean(list(options.values()),axis=0)
        selected=options.get(choice['selected'],v(sample,base))
        g=[dict(r,best_nonzero=a,average=mean,selected=b) for r,a,b,mean in zip(sample,near,selected,avg)]
        for key in [base,'selected','best_nonzero','average']:
            results.append(dict(base=base,method=key,preferred_price=choice['preferred_price'],gain_over_original=metrics(g,key)['gain'],**metrics(g,key,base)))
            for r in g:details.append(dict(base=base,method=key,ticker=r['ticker'],price=r[base],outcome=r['short'],forecast=r[key]))
    write(out/'challengers.csv',results);write(out/'challenger_rows.csv',details)
    return dict(trials=len(BASES)*len(OPTIONS)*len(GATES),preferred=next(q for q in choices if q['preferred_price']))

