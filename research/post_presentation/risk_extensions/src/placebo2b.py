"""Post-hoc benchmark and event-alignment diagnostics."""
import numpy as np
from targets2b import metric,feature_sets,truth,predict_prices
from evaluation2b import groups,stats,v,loss,gain
from sections import write

def shuffle_index(z, key, rng, profiles, n=5000):
    strata=[r['filed'][:7]+(r['label'] if key=='month_and_label' else '') for r in z]
    order=np.tile(np.arange(len(z)),(n,1))
    movable=0
    for group in sorted(set(strata)):
        j=np.where(np.array(strata)==group)[0]
        if len(np.unique(profiles[j],axis=0))<2:continue
        movable+=len(j)
        order[:,j]=j[rng.random((n,len(j))).argsort(axis=1)]
    return order,movable

def diagnostics(cases,grid,rows,out):
    X=feature_sets(cases)['combined']
    rng=np.random.default_rng(123457)
    table=groups(rows)
    all_index={r['case']:i for i,r in enumerate(cases)}
    score=[];placebo=[];detail=[]
    for k in ('total','idio','down','idio126'):
        y=np.array([truth(r,k,'refresh') for r in cases],float)
        trained=np.array([row[1] if row else np.nan for row in predict_prices(grid,cases,k,'refresh')])
        easy=np.full(len(y),np.nan)
        for i,r in enumerate(cases):
            if not r['end_short']:continue
            x,m=r['at21'];beta=r['measure'][k]['beta']
            easy[i]=.5*(metric(x,m,k,beta)+r['measure'][k]['first'])
            assert abs(metric(x[-21:],m[-21:],k,beta)-r['measure'][k]['first'])<1e-10
        for g in ('Dow','FY26','Feb','Offcycle'):
            z=table[g,k,'refresh'];ids=np.array([all_index[r['case']] for r in z])
            assert np.allclose(y[ids],v(z,'actual'))
            old={r['case']:r for r in table[g,k,'later']}
            group=X[ids]
            for model,pr in [('regression',trained),('rolling_mean',easy)]:
                matrix=[]
                for r,i in zip(z,ids):
                    past=[j for j,u in enumerate(cases) if u['cohort']=='Dow' and u['end_main']<r['origin']]
                    assert all(np.isfinite(pr[past]))
                    mu=X[past].mean(0);std=X[past].std(0).clip(min=.15)
                    A=(X[past]-mu)/std
                    w=np.linalg.solve(A.T@A+80*np.eye(A.shape[1]),A.T@(y[past]-pr[past]))
                    matrix.append(np.maximum(.001,pr[i]+((group-mu)/std)@w))
                matrix=np.vstack(matrix);matching=np.diag(matrix);actual=y[ids];baseline=pr[ids]
                if model=='regression':
                    assert np.max(abs(matching-v(z,'combined')))<1.e-10
                for j,r in enumerate(z):
                    detail.append(dict(cohort=g,task=k,case=r['case'],model=model,asof=r['origin'],
                        actual=actual[j],price=baseline[j],combined=matching[j],label=r['label']))
                for name,p in [('same_model',baseline),('updated_regression',v(z,'price')),('updated_rolling',easy[ids]),
                               ('filing_regression',v([old[r['case']] for r in z],'price')),('updated_mix',v(z,'mix'))]:
                    score.append(dict(cohort=g,task=k,updated_model=model,reference=name,**stats(actual,matching,p,False)))
                for key in ('month','month_and_label'):
                    order,movable=shuffle_index(z,key,rng,group)
                    null=100*np.mean(abs(actual-matrix[np.arange(len(group)),order]),axis=1)
                    mae=100*np.mean(abs(actual-matching))
                    placebo.append(dict(cohort=g,task=k,price_model=model,strata=key,n=len(z),movable=movable,
                        permutations=len(null),base_mae=100*np.mean(abs(actual-baseline)),matched_mae=mae,
                        shuffled_mean_mae=null.mean(),shuffled_lo=np.percentile(null,2.5),shuffled_hi=np.percentile(null,97.5),
                        shuffled_as_good_or_better=(1+sum(null<=mae+1e-10))/(len(null)+1) if movable else ''))
    write(out/'shuffles.csv',placebo)
    write(out/'benchmark_checks.csv',score)
    write(out/'benchmark_cases.csv',detail)
