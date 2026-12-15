"""Conditional permutation within established event labels. No labels change during fitting."""
from fit import *
from metrics_2b import v
from robust import weights

def run(rows,grid,out,reps=2000):
    rng=np.random.default_rng(131526)
    key=np.flatnonzero([x['filed']>=split for x in rows])
    flags=design(rows,'')['events']
    eligible=flags[:,0]==1
    assert np.all(flags[~eligible,2:]==0)
    records=read(out/'predictions.csv')
    table=[];raw=[]
    for strat in ['year','quarter']:
        stratum=np.array([r['filed'][:4] if strat=='year' else r['quarter'] for r in rows])
        plan=np.tile(np.arange(len(rows)),(reps+1,1))
        for cell in sorted(set(stratum)):
            j=np.flatnonzero((stratum==cell)&eligible)
            plan[1:,j]=j[rng.random((reps,len(j))).argsort(axis=1)]
        assert np.all(flags[plan,:2]==flags[None,:,:2])
        data=flags[plan]
        changed=(data[1:]!=flags[None,:,:]).any(axis=2).sum(axis=1).mean()
        for t in ['short','medium']:
            g=[x for x in records if x['task']==t and x['mode']=='rolling']
            y=v(g,'actual')
            price=price_models(rows,grid,t)[0]['incumbent']
            assert max(abs(price[key]-v(g,'incumbent')))<1e-9
            residual=arr(rows,level(t))-price
            pred=np.zeros((len(plan),len(key)))
            for current,hist in prior(rows,t,'rolling',''):
                if current[0]<key[0]:continue
                assert len(hist)>=8
                block=data[:,hist];center=block.mean(1,keepdims=True);s=block.std(1,keepdims=True).clip(min=.15)
                z=(block-center)/s
                Zt=z.transpose(0,2,1)
                w=np.linalg.solve(Zt@z+80*np.eye(5),Zt@residual[hist,None])
                est=price[current]+(((data[:,current]-center)/s)@w)[:,:,0]
                pred[:,np.searchsorted(key,current)]=est if t=='short' else np.maximum(.001,est)
            assert max(abs(pred[0]-v(g,'incumbent_events')))<1e-9
            P=price[key];labels=v(g,'incumbent_labels')
            all_rules=weights(v(g,'previous_vix')) if t=='short' else {'always':np.ones(len(g))}
            gains={};loss={}
            for name,w in all_rules.items():
                loss[name]=np.mean(abs(y-(P+w*(labels-P))))*100
                gains[name]=loss[name]-np.mean(abs(y[None,:]-(P+w*(pred-P))),axis=1)*100
            family=np.max(np.column_stack(list(gains.values())),axis=1)
            for name,gain in gains.items():
                table.append(dict(task=t,shuffle_within=strat,rule=name,original_labels_preserved=len(rows),
                    eligible_yes=int(eligible.sum()),mean_affected=changed,draws=reps,
                    verdict_mae=loss[name],evidence_mae=loss[name]-gain[0],increment=gain[0],
                    single_tail=(1+sum(gain[1:]>=gain[0]-1e-12))/(1+reps),
                    family_tail=(1+sum(family[1:]>=gain[0]-1e-12))/(1+reps)))
            raw.extend(dict(task=t,shuffle_within=strat,draw=i,**{k:z[i] for k,z in gains.items() if k in ['always','lt20']},
                       best=family[i]) for i in range(1,len(plan)))
    write(out/'quote_controls.csv',table)
    write(out/'quote_randomizations.csv',[dict(task=r['task'],shuffle_within=r['shuffle_within'],draw=r['draw'],
        always=r['always'],lt20=r.get('lt20',''),best=r['best']) for r in raw])
    return dict(conditional_shuffles=2*reps,refits=len(raw),preserved_labels=len(rows))

