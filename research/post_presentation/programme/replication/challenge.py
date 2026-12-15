"""Additional checks after seeing both matched group results. Keep all variants."""
from data import *
import shutil
from paired_eval import block_id,stat,detail
from itertools import combinations
from statistics import mean
def verify():
    assert digest(D/'SUPPLEMENT.md')==(D/'supplement.sha256').read_text().split()[0]
    d2=POST/'djia30_review/IEDA4000H_Experiments/review'
    d3=POST/'evidence_lab/review'
    assert digest(d2/'second_AI.csv')==(d2/'commitment.txt').read_text().splitlines()[1].split()[0]
    for line in (d3/'SHA256SUMS').read_text().splitlines():
        h,f=line.split(None,1);assert digest(d3/f)==h
    h={x['case']:x for x in rows(E/'output/filings.csv') if x['cohort']=='Dow'}
    ids=sorted(h,key=lambda k:hashlib.sha256(('IEDA4000H|20261212|'+k).encode()).hexdigest())[:24]
    b={r['case']:r['second_AI'] for r in rows(d2/'second_AI.csv')}
    c={r['case']:r['third'] for r in rows(d3/'third_AI.csv')}
    tab=rows(POST/'evidence_lab/output/judgments.csv')
    assert len(h)==119 and ids==[q['case'] for q in tab]==[q['case'] for q in rows(d2/'selection.csv')]
    for x in tab:
        k=x['case']; assert [x[u] for u in ('first','second','third')]==[h[k]['label'],b[k],c[k]]
        assert int(x['unanimous'])==int(h[k]['label']==b[k]==c[k])
    return {r['case']:r for r in tab}
def allocations(z,ids):
    active=sum(x['apply'] for x in z);obs=sum(x['saved_pp'] for x in z)
    alternatives=[]
    for style in ('any','block','decision','block_and_decision'):
        def cell(i):
            return ('all' if style=='any' else (ids[i] if 'block' in style else '',z[i]['decision'] if 'decision' in style else ''))
        want=Counter(cell(i) for i,x in enumerate(z) if x['apply'])
        alt=[sum(z[i]['potential_pp'] for i in ind)
             for ind in combinations(range(len(z)),active) if Counter(cell(i) for i in ind)==want]
        alternatives.append(dict(sample=z[0]['sample'],control=style,n=len(z),active=active,choices=len(alt),tied_or_better=sum(v>=obs-1e-9 for v in alt),
            average_saving_pp=mean(alt)/len(z),observed_saving_pp=obs/len(z)))
    return alternatives
def run_core(dest):
    table=verify();allrec,grid,_=load()
    cases=[r for r in allrec if r['cohort']!='History']
    by={r['case']:i for i,r in enumerate(cases)}
    for r in cases+grid:eng.build_targets(r)
    prev=eng.predict_prices(grid,cases,'down','refresh')
    truth=np.array([r['truth']['down'] for r in cases])
    anchors={'rolling':np.array([.5*(metric(r['recent'][0,-63:],'down')+metric(r['recent'][0,-21:],'down')) for r in cases]),
             'regression':np.array([x[1] for x in prev]),'blend':np.array([x[2] for x in prev])}
    old={x['case']:x for x in rows(OUT/'gate_cases.csv')}
    current={x['case']:x for x in rows(OUT/'predictions.csv') if x['task']=='down' and x['origin']=='refresh'}
    full=eng.feature_sets(cases)['combined']
    g=[r for r in cases if r['case'] in table or r['case'] in old]
    assert len(g)==31 and len(old)==17 and len(set(table)&set(old))==10
    trials=[];bench=[];raw=[];skips=[];sel=[];conditions=[];drops=[];rng=np.random.default_rng(20261213)
    for r in g:
        k=r['case'];i=by[k];a=r['end_short'];st=r['start_long']
        tag=r['cohort'] if r['score'] else 'Development'
        if k in table:
            v=table[k]
            gate=int(v['unanimous']);votes='/'.join(v[u] for u in ('first','second','third'))
        else:
            gate=int(old[k]['unanimous']);votes=old[k]['readings']
        assert gate==int(len(set(votes.split('/')))==1)
        tr=[j for j,t in enumerate(cases) if t['cohort']=='Dow' and t['end_main']<a]
        assert i not in tr and a<st
        if len(tr)<15:
            assert tag=='Development'
            skips.append(dict(case=k,day21=a,n=len(tr),reason='Fewer than 15 completed prior training outcomes'));continue
        def update(name='rolling',lam=80,train=tr):
            # Independent augmented least squares formulation.
            base=anchors[name]
            p=full[train];avg=p.mean(0);sd=np.maximum(.15,p.std(0));zz=(p-avg)/sd
            design=np.vstack((zz,math.sqrt(lam)*np.eye(len(avg))))
            w=np.linalg.lstsq(design,np.r_[truth[train]-base[train],np.zeros(len(avg))],rcond=None)[0]
            return max(.001,base[i]+((full[i]-avg)/sd)@w)
        y=truth[i];p=anchors['rolling'][i];e=update();pred=e if gate else p
        if k in old:
            for key,x in [('baseline',p),('original',e),('gate',pred),('actual',y)]:check(old[k][key],x)
            assert old[k]['readings']==votes
        row=dict(sample=tag,case=k,ticker=r['ticker'],start=st,end=r['end_main'],month=r['filed'][:7],decision=r['label'],
            votes=votes,apply=gate,n_train=len(tr),train_end=max(cases[j]['end_main'] for j in tr),
            actual=y,baseline=p,event=e,gate=pred,potential_pp=(abs(p-y)-abs(e-y))*100,saved_pp=(abs(p-y)-abs(pred-y))*100)
        raw.append(row)
        early=(dt.date.fromisoformat(a)-dt.timedelta(days=30)).isoformat()
        other=[j for j in tr if cases[j]['ticker']!=r['ticker']]
        delayed=[j for j in tr if cases[j]['end_main']<early]
        assert min(len(other),len(delayed))>=15
        variants=[('rolling',p,e),('smoother_20',p,update(lam=20)),('smoother_240',p,update(lam=240)),
                  ('other_issuer',p,update(train=other)),('embargo',p,update(train=delayed)),
                  ('regression',anchors['regression'][i],update('regression')),('blend',anchors['blend'][i],update('blend'))]
        if k in current:
            variants+=[('multi_vix',float(current[k]['vix_model']),float(current[k]['events']))]
        for method,b,h in variants:
            trials.append(dict(sample=tag,case=k,variant=method,actual=y,base=b,event=h,gated=h if gate else b))
    assert len(raw)==25 and len(skips)==6
    for tag in ['Dow','FY26','Development']:
        sub=[r for r in raw if r['sample']==tag]
        ids=block_id(sub)
        sel+=allocations(sub,ids)
        moves={}
        for i,r in enumerate(sub):
            r['block']=ids[i];c=cases[by[r['case']]]
            moves.update({d:abs(x) for d,x in zip(c['days'],c['post'][1,21:])})
        shock=max(moves,key=moves.get)
        use=np.mean([x['apply'] for x in sub])
        for variant in sorted({r['variant'] for r in trials if r['sample']==tag}):
            ss=[x for x in trials if x['variant']==variant and x['sample']==tag]
            assert [x['case'] for x in ss]==[x['case'] for x in sub]
            base,events,applied,y=np.array([[x['base'],x['event'],x['gated'],x['actual']] for x in ss]).T
            xx=stat(base,applied,y);diag=detail(sub,base,applied,y,shock,rng,True)
            bench.append(dict(sample=tag,variant=variant,**xx,**diag,fractional_gain=stat(base,base+use*(events-base),y)['mae_gain'],
                              all_gain=stat(base,events,y)['mae_gain']))
        for i in sorted(set(ids)):
            keep=[x for x in sub if x['block']!=i]
            if not keep:continue
            drops.append(dict(sample=tag,dropped=','.join(r['case'] for r in sub if r['block']==i),n_left=len(keep),active_left=sum(x['apply'] for x in keep),
                  gain=100*sum(r['saved_pp']/100 for r in keep)/sum(abs(r['actual']-r['baseline']) for r in keep)))
        for cond in ('yes','no','review','split'):
            subset=[x for x in sub if (cond=='split' and not x['apply']) or (x['apply'] and x['decision']==cond)]
            if subset:conditions.append(dict(sample=tag,decision=cond,n=len(subset),saved_pp=sum(x['saved_pp'] for x in subset)/len(sub),
                            if_applied_pp=sum(x['potential_pp'] for x in subset)/len(sub),cases=','.join(x['case'] for x in subset)))
    for name,book in [('cases',raw),('omitted',skips),('tests',bench),('allocations',sel),('conditions',conditions),('exposure',drops),('trials',trials)]:
        write(dest/(name+'.csv'),book)
    print('PASS 24 original selections, 17 later and 8 development pairs checked,',len(bench),'stress settings.')
    for x in bench:
        if x['variant']=='rolling':
            print(x['sample'],*(str(k)+'='+str(round(float(x[k]),4)) if x[k]!='' else 'NA' for k in ['mae_gain','fractional_gain','blocks','block_min','block_flip','outside_shock']))
if __name__=='__main__':
    if not __debug__:raise ValueError('Assertions required')
    store=D/'challenge'
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);run_core(root)
        if '--create' in sys.argv:shutil.copytree(root,store)
        else:
            from replay import compare
            for f in root.glob('*.csv'):compare(f,store/f.name)

