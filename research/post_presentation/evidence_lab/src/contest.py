"""Select models on matured pre-2025 observations and score the later cohort."""
import numpy as np, sys
from pathlib import Path
from collections import Counter
from itertools import combinations
from read_pairs import dump,table,digest,root
from features import add_paths,by
from markets import price_bank,select,stack
from metrics import stats,contrast,holm,agreement
from adjustments import run as adjust,FAMILIES
CUT='2025-01-01'
def load(p,inputs):
    old=add_paths(p)
    from tableio import typed
    from attention import make_items
    earlier=p/'post_presentation/decision_study'
    events=typed(earlier/'data/events.csv');grid=typed(earlier/'data/grid.csv')
    assert len(events)==119 and len(grid)==1764
    make_items(events)
    feats=by(typed(inputs/'features.csv'))
    q=by(table(old.parent/'IEDA4000H_Results/reconciliation.csv'))
    third=by(table(root/'review/third_AI.csv'))
    for k in (root/'review/SHA256SUMS').read_text().splitlines():
        h,file=k.split()
        assert digest((root/'review'/file).read_bytes())==h
    assert q.keys()==third.keys()
    reading=[]
    for r in events:
        case=r['case'];z=feats[case]
        r.update(z)
        from tableio import rank
        r['volume']=rank(r['changed'],[x['changed'] for x in events if x['filed']<r['filed']])
        if r['old_change_volume']!='':assert abs(r['volume']-r['old_change_volume'])<1e-10
        r['dist']=np.log1p(1000*r['novelty'])
        r['order']=np.log1p(100*r['order'])
        r['first']=r['label'];r['third']=r['label']
        r['quarter']=r['filed'][:4]+'Q'+str((int(r['filed'][5:7])-1)//3+1)
        if case in third:
            r['third']=third[case]['third']
            assert q[case]['first']==r['label'] and q[case]['second']==r['second']
            labs=[r['label'],r['second'],r['third']]
            v,c=Counter(labs).most_common(1)[0]
            reading.append(dict(id=q[case]['id'],case=case,first=labs[0],second=labs[1],third=labs[2],
                         unanimous=int(len(set(labs))==1),triage='consistent' if c==3 else 'mixed' if c==2 else 'all differ',
                         majority_if_any=v if c>=2 else 'none'))
        if not r['second']:r['second']=r['first']
    assert len(reading)==24
    return events,grid,by(table(earlier/'output/predictions.csv')),sorted(reading,key=lambda x:x['id'])

def run(p,inputs,out):
    out.mkdir(exist_ok=False)
    rows,grid,prev,reading=load(p,inputs)
    dump(out/'judgments.csv',reading)
    dump(out/'agreement.csv',[agreement(reading,a,b) for a,b in combinations(['first','second','third'],2)])
    rng=np.random.default_rng(13012027)
    later=np.array([r['filed']>=CUT for r in rows]);ids=np.flatnonzero(later)
    ready=np.array([r['prior_n']>=8 for r in rows]);assert sum(later)==49 and sum(ready)==111
    laterrows=[rows[i] for i in ids]
    records=[];paths=[];metrics=[];pair=[];clock=[];chosen=[];folds=[];seeds={}
    for h in ('short','medium','update'):
        short=h=='short';update=h=='update';tar='short' if short else 'medium'
        end='end_short' if short else 'end_main'
        y=stack(rows,tar)
        dev=ready & np.array([r[end]<CUT for r in rows])
        assert not np.any(later & dev)
        ref=np.zeros(len(rows)) if short else stack(rows,'fv63')
        annual={y0:np.array([r['filed'].startswith(y0) for r in rows]) for y0 in ('2025','2026')}
        keys,M,index,dates=price_bank(rows,grid,h);clock+=dates
        base=M[:,index]
        oldkey='refresh' if update else 'p_'+tar
        for j in np.flatnonzero(ready):
            assert abs(base[j]-float(prev[rows[j]['case']][oldkey]))<1e-9,(h,rows[j]['case'])
        report={'reference':ref,'incumbent':base}
        for lab,field in [('old_events',h+'_events'),('old_text',h+'_text'),('old_combined',h+'_agent')]:
            report[lab]=np.array([float(prev[r['case']][field]) if ready[i] else base[i] for i,r in enumerate(rows)])
        def compete(name,keys,bank):
            winners,avg,err=select(y,bank,dev)
            # Verify the selection inputs after deleting the entire evaluation sample.
            idx2,_,_=select(y[dev],bank[dev],np.ones(sum(dev),bool))
            assert winners==idx2
            scores=100*np.abs(y[later,None]-bank[later]).mean(0)
            for j,key in enumerate(keys):
                records.append(dict(task=h,family=name,spec=key,completed_development=sum(dev),development_mae=100*err[j],
                    later_n=49,later_mae=scores[j],development_selection=winners.index(j)+1 if j in winners else 0))
            for position,i in enumerate(winners):
                chosen.append(dict(task=h,family=name,rank=position+1,spec=keys[i],development_mae=err[i]*100))
            folds.append(dict(task=h,family=name,cutoff=CUT,last_dev_outcome=max(rows[j][end] for j in np.flatnonzero(dev)),
                       first_later_origin=min(r['end_short' if update else 'filed'] for r in laterrows),count=len(keys),selected=5))
            report[name]=avg;report[name+'_single']=bank[:,winners[0]]
            return winners,avg
        _,price=compete('price',keys,M)
        seeds[h]=dict(old=index,sel=[keys.index(d['spec']) for d in chosen if d['task']==h and d['family']=='price'])
        # Two price anchors. The same inputs and estimator are used inside each contrast.
        for tag,anchor in [('locked',base),('tuned',price)]:
            for fam in FAMILIES:
                name=tag+'_'+fam
                ks,bank,cutoffs=adjust(rows,h,y,anchor,fam)
                winners,_=compete(name,ks,bank)
                seeds[h][name]=winners
                if tag=='locked' and fam in ('agent','text'):
                    lab={'agent':'old_events','text':'old_text'}[fam]
                    code={'agent':'yes+fin+unresolved/raw/20/1.0','text':'score+original+dist/raw/80/1.0'}[fam]
                    assert np.max(abs(report[lab][ready]-bank[ready,ks.index(code)]))<1e-9
            for date,n,last in cutoffs:
                if last:assert last<date
        for name,pred in report.items():
            for yy,mask in [('later',later)]+list(annual.items()):
                metrics.append(dict(task=h,method=name,cohort=yy,**stats(y[mask],pred[mask],ref[mask])))
        for i in ids:
            x=rows[i]
            paths.append(dict(task=h,case=x['case'],ticker=x['ticker'],filed=x['filed'],origin=x['end_short' if update else 'filed'],
                outcome_end=x[end],actual=y[i],**{k:pred[i] for k,pred in report.items()}))
        for a,b in [('incumbent','price'),('incumbent','locked_text'),('locked_text','locked_order'),
              ('incumbent','locked_agent'),('locked_text','locked_combined'),('price','tuned_text'),
              ('tuned_text','tuned_order'),('price','tuned_agent'),('tuned_text','tuned_combined'),
              ('incumbent','tuned_combined'),('old_events','locked_agent')]:
            pair.append(dict(task=h,**contrast(a,b,laterrows,y[later],report[a][later],report[b][later],rng)))
        print(h,sum(dev),'mature earlier observations.',len(keys)+len(ks)*8,'specifications.',flush=True)
    holm(pair)
    for name,vals in [('specifications',records),('later_predictions',paths),('performance',metrics),('contrasts',pair),
                      ('price_timing',clock),('choices',chosen),('selection',folds)]:dump(out/(name+'.csv'),vals)
    return seeds
if __name__=='__main__':run(*map(Path,sys.argv[1:]))

