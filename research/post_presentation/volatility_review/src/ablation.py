"""Investigate quote feature sparsity. These comparisons cannot identify a single best specification."""
from fit import *
from metrics_2b import v,metrics

def run(rows,grid,folder):
    pred=read(folder/'predictions.csv')
    x=design(rows,'')['events']
    count=[];tab=[]
    for i,k in enumerate(['yes','review','financial_words','amount_or_percent','adverse_words']):
        for group,mask in [('all',[True]*len(rows)),('later',[r['filed']>=split for r in rows]),
                           ('previous',[r['filed']<split for r in rows])]:
            count.append(dict(sample=group,feature=k,n=sum(mask),positive=int(sum(x[mask,i])),
                     company_count=len({r['ticker'] for j,r in enumerate(rows) if mask[j] and x[j,i]})))
    write(folder/'feature_counts.csv',count)
    ix=np.flatnonzero([r['filed']>=split for r in rows])
    specs={'verdict':[0,1],'plus_financial':[0,1,2],'plus_amount':[0,1,3],'plus_adverse':[0,1,4],
        'drop_financial':[0,1,3,4],'drop_amount':[0,1,2,4],'drop_adverse':[0,1,2,3],'full':[0,1,2,3,4]}
    for task in ['short','medium']:
        test=[x for x in pred if x['mode']=='rolling' and x['task']==task]
        price=price_models(rows,grid,task)[0]['incumbent']
        clock=prior(rows,task,'rolling','')
        flags=v(test,'previous_vix')<20
        sample={'all':np.ones(len(ix),bool),'2025':np.array([r['filed'][:4]=='2025' for r in test]),
                'partial_2026':np.array([r['filed'][:4]=='2026' for r in test]),
                'omit_amount_issuers':np.array([r['ticker'] not in {rows[k]['ticker'] for k in ix if x[k,3]} for r in test]),
                'yes':np.array([r['original']=='yes' for r in test]),
                'no_or_review':np.array([r['original']!='yes' for r in test])}
        for penalty in [20,80,240]:
            for spec,j in specs.items():
                alt=change(x[:,j],arr(rows,level(task)),price,clock,task,pen=penalty)[ix]
                if penalty==80 and spec in ('verdict','full'):
                    k='incumbent_events' if spec=='full' else 'incumbent_labels'
                    assert max(abs(alt-v(test,k)))<1e-9
                for gate in (['always','lt20'] if task=='short' else ['always']):
                    z=alt if gate=='always' else np.where(flags,alt,price[ix])
                    for sub,keep in sample.items():
                        group=[dict(r,proposal=a) for r,a,ok in zip(test,z,keep) if ok]
                        stats=metrics(group,'proposal');ref=metrics(group,'incumbent')
                        tab.append(dict(task=task,penalty=penalty,features=spec,rule=gate,sample=sub,price_mae=ref['mae'],
                                    gain_pp=ref['mae']-stats['mae'],**stats))
    write(folder/'quote_ablation.csv',tab)
    return dict(rows=len(tab),later_amount_count=int(x[ix,3].sum()))

