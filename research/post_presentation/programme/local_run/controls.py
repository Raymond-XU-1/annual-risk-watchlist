"""Post-hoc coverage controls for the fixed consensus rule. No additional fitting."""
import shutil
from rescore import *
from statistics import mean
from itertools import combinations
DEST=D/'diagnostics'
def checks():
    book=rows(D/'output/matched_cases.csv')
    scores=rows(D/'output/scores.csv')
    policy=[];impact=[]
    for row in scores:
        if row['scope']!='all':continue
        tag={k:row[k] for k in ('task','window','anchor','metric')}
        t=row['task'];method=row['method']
        chosen=[r for r in book if all(r[k]==v for k,v in tag.items() if k!='metric')]
        def err(r,m):return loss(t,float(r[m]),float(r['actual']))
        ref=[err(r,'reference') for r in chosen]
        close(mean(ref),row['reference'])
        close(mean(err(r,method) for r in chosen),row['loss'])
        if method not in ('unanimous','strict'):continue
        key='decision_match' if method=='unanimous' else 'coding_match'
        for r in chosen:
            close(float(r['mean']),mean(float(r[k]) for k in NAMES))
            close(r[method],r['mean' if r[key]=='1' else 'reference'])
        delta=[e-err(r,'mean') for r,e in zip(chosen,ref)]
        eligible=[i for i,r in enumerate(chosen) if r[key]=='1']
        kept=sum(delta[i] for i in eligible)
        close(kept/sum(ref)*100,row['gain_pct'])
        all_rules=[sum(delta[i] for i in z) for z in combinations(range(len(chosen)),len(eligible))]
        # Some selected relative predictions are zero updates because of the VIX rule.
        effective=sum(abs(float(r[method])-float(r['reference']))>1e-12 for r in chosen)
        policy.append(dict(**tag,method=method,n=len(chosen),eligible=len(eligible),changed=effective,
           applied_to=','.join(chosen[i]['ticker'] for i in eligible),matched_count=len(all_rules),at_least_as_good=sum(s>=kept-1e-12 for s in all_rules),
           matched_mean_pct=mean(all_rules)/sum(ref)*100,realized_pct=float(row['gain_pct'])))
        if t=='down' and row['window']=='refresh' and method=='unanimous':
            for r in chosen:
                impact.append(dict(anchor=row['anchor'],ticker=r['ticker'],eligible=int(r[key]),as_of=r['asof'],
                                   baseline=err(r,'reference'),original=err(r,'original'),prior=err(r,'prior'),local=err(r,'local'),all_mean=err(r,'mean'),consensus=err(r,method),
                                   loss_saved=err(r,'reference')-err(r,method)))
    assert len(policy)==94 and len(impact)==21
    return policy,impact
def simple():
    # Direct computation from the frozen return arrays. Do not treat the 21 and 63 days as independent.
    with tempfile.TemporaryDirectory() as t:cases,_=base.load(P,Path(t))
    group=[r for r in cases if r['cohort']=='FY26' and r['end_main']]
    saved={r['ticker']:r for r in rows(D/'output/matched_cases.csv') if r['task']=='down' and r['window']=='refresh' and r['anchor']=='rolling'}
    assert len(group)==len(saved)==7
    def value(d):return math.sqrt(sum(min(x,0.)**2 for x in d)*252/len(d))
    obs=[]
    for c in group:
        r=saved[c['ticker']];pre=c['pre'][0];post=c['post'][0]
        assert len(post)==63 and len(pre)>=63
        x=value(post[:21])
        # Check the actual 63-session trailing array used by the programme, including session boundaries.
        a=value(c['at21'][0])
        close(value(post[21:]),r['actual'])
        close((x+a)/2,r['reference'])
        obs.append(dict(ticker=c['ticker'],actual=100*float(r['actual']),trailing_21=100*x,trailing_63=100*a,
                        mean_21_63=100*float(r['reference']),consensus=100*float(r['unanimous'])))
    def score(k):
        loss=[abs(r[k]-r['actual']) for r in obs];test=[abs(r['consensus']-r['actual']) for r in obs]
        return dict(method=k,n=len(loss),mae=mean(loss),consensus_change_pct=100*(1-mean(test)/mean(loss)),consensus_wins=sum(x+1e-10<y for x,y in zip(test,loss)))
    return obs,[score(k) for k in ('trailing_21','trailing_63','mean_21_63','consensus')]
def main(create=False):
    p,i=checks();v,s=simple()
    if create:
        DEST.mkdir(exist_ok=True)
        assert not list(DEST.glob("*.csv"))
    with tempfile.TemporaryDirectory() as a:
        from replay import compare as cmp
        for key,d in [('apply_same_count',p),('contributions',i),('downside_raw',v),('simple_controls',s)]:
            path=Path(a)/(key+'.csv');write(path,d)
            if create:shutil.copyfile(path,DEST/path.name)
            else:cmp(path,DEST/path.name)
    print('PASS 94 controls, 21 same-date contributions and seven direct downside recomputations.')
if __name__=='__main__':
    if not __debug__:raise SystemExit('Enable assertions')
    main('--create' in sys.argv)

