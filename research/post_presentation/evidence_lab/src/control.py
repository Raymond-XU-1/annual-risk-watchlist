"""Independent numerical and operational cross-checks. No imports from model or routing code."""
import csv,math,statistics,json,os,sys,subprocess,tempfile,shutil,zipfile,re
from pathlib import Path
from collections import Counter
from datetime import date
from statistics import mean
from reprice import read,fit

def score_checks(lab):
    get=lambda name:read(lab/'output'/(name+'.csv'))
    picks=get('choices')
    bank=get('specifications')
    assert len(bank)==3206 and len(picks)==135
    lookup={(r['task'],r['family'],r['spec']):r for r in bank}
    for row in picks:
        b=lookup[row['task'],row['family'],row['spec']]
        assert row['rank']==b['development_selection'] and b['development_mae']==row['development_mae']
    for row in get('selection'):
        assert row['last_dev_outcome']<row['cutoff']<row['first_later_origin']
    audit=get('judgments')
    for row in get('agreement'):
        a,b=row['pair'].split(' vs ')
        expected=sum(Counter(r[a] for r in audit)[k]*Counter(r[b] for r in audit)[k] for k in ['yes','no','review'])/len(audit)**2
        same=sum(r[a]==r[b] for r in audit)
        assert same==int(row['same']) and abs((same/len(audit)-expected)/(1-expected)-float(row['kappa']))<1e-10
    later=get('later_predictions')
    assert len({(row['task'],row['case']) for row in later})==len(later)==147
    assert len({r['ticker'] for r in later})==30
    diffs=[]
    for t in get('performance'):
        part=[r for r in later if r['task']==t['task'] and (t['cohort']=='later' or r['filed'][:4]==t['cohort'])]
        errors=lambda k:[abs(float(z['actual'])-float(z[k]))*100 for z in part]
        q=errors(t['method'])
        ss=sum(e*e for e in q)
        assert len(q)==int(t['n'])
        for key,x in [('mae',mean(q)),('rmse',math.sqrt(ss/len(q))),('r2',1-ss/sum(e**2 for e in errors('reference')))]:
            diffs.append(abs(float(t[key])-x))
    adj=0
    for i,r in enumerate(sorted(get('contrasts'),key=lambda r:float(r['issuer_p']))):
        group=[t for t in later if t['task']==r['task']]
        g=[100*(abs(float(t['actual'])-float(t[r['base']]))-abs(float(t['actual'])-float(t[r['alternative']]))) for t in group]
        assert sum(x>1e-10 for x in g)==int(r['wins'])
        diffs.extend([abs(mean(g)-float(r['gain_pp'])),abs(mean(g)*100/float(r['mae_base'])-float(r['gain_pct']))])
        adj=max(adj,min(1.,(33-i)*float(r['issuer_p'])))
        assert abs(adj-float(r['holm']))<1e-10
    assert max(diffs)<1e-9 and len(get('contrasts'))==33
    return dict(settings=len(bank),third_read_cases=len(audit),unanimous=sum(len({r['first'],r['second'],r['third']})==1 for r in audit),
        metric_checks=len(diffs),max_metric_error=max(diffs),holm_below_05=sum(float(r['holm'])<.05 for r in get('contrasts')))

def queues(project,lab):
    path=lab/'output'
    c=read(path/'queue_cases.csv')
    v=read(path/'queue_performance.csv')
    assert len(v)==225 and len(read(path/'queue_search.csv'))==330
    old=read(project/'post_presentation/decision_study/output/dispatch.csv')
    seen={}
    for t in v:
        rule=t['rule']
        subset=[r for r in c if r['rule']==rule]
        assert len({x['case'] for x in subset})==49
        capacity=int(t['quota_per_5'])
        deadline=9999 if t['max_days']=='open' else int(t['max_days'])
        code='label' if t['judge']=='first' else t['judge']
        days=sorted(set(r['filed'] for r in subset))
        selected={}
        for d in days:
            eligible=[r for r in subset if r['filed']<=d]
            cap=round(len(eligible)*capacity/5)
            def wait(z):return (date.fromisoformat(d)-date.fromisoformat(z['filed'])).days
            ranking=sorted((r for r in eligible if r['case'] not in selected and wait(r)<=deadline),
                           key=lambda x:(-float(x['score']),x['filed'],x['case']))
            for r in ranking:
                if len(selected)==cap:break
                selected[r['case']]=wait(r)
        hits=sum(x[code]=='yes' and x['case'] in selected for x in subset)
        assert (len(selected),hits,max(selected.values()))==(int(t['slots']),int(t['found']),int(t['max_wait']))
        p=[float(x['score']) for x in subset if x[code]=='yes']
        n=[float(x['score']) for x in subset if x[code]=='no']
        assert abs(mean(.5 if abs(a-b)<=1e-12 else int(a>b) for a in p for b in n)-float(t['auc_definite']))<1e-9
        if deadline==7 and capacity==2 and code=='label':
            assert selected=={r['case']:int(r['wait']) for r in subset if int(r['selected'])}
            seen[rule]=set(selected)
            if rule in ('price','score','sentences'):
                name='volume_rank' if rule=='sentences' else rule
                earlier={r['case']:int(r['days_waited']) for r in old if r['policy']=='week_expiry' and r['quota_per_5']=='2' and r['method']==name and r['read']=='1'}
                assert selected==earlier
    return dict(routing_checks=len(v),same_selections=len(seen['score']&seen['sentences']),score_only=sorted(seen['score']-seen['sentences']),
                sentence_only=sorted(seen['sentences']-seen['score']))

def watchlist(project):
    p=project/'post_presentation'
    package=p/'github/annual-risk-watchlist'
    with zipfile.ZipFile(p/'annual-risk-watchlist-source.zip') as f:
        assert len(f.namelist())==7 and f.testzip() is None
        assert 'https://github.com/openJiuwen-ai/jiuwenswarm' in f.read('README.md').decode()
        for name in f.namelist():
            assert not Path(name).is_absolute() and '..' not in Path(name).parts
            assert f.read(name)==(package/name).read_bytes() and b'/' + b'Users/' not in f.read(name)
    hd=p/'fresh_run/inputs/HD-2022-2023'
    paths=p/'djia30_review/IEDA4000H_Experiments/fresh/runs'
    rows={}
    for y in [2022,2023]:
        text=(hd/(str(y)+'-8.txt')).read_text().splitlines()
        i=next(j for j,t in enumerate(text) if t.startswith(str(y)+' |') and text[j+1].startswith('Net sales |'))
        def val(field):
            s=next(t for t in text[i+1:i+11] if t.startswith(field+' |'))
            return int(re.search(r'\d[\d,]*',s).group(0).replace(',',''))
        a,g,o,s,d=[val(k) for k in ['Net sales','Gross profit','Operating income','Selling, general and administrative','Depreciation and amortization']]
        assert g-s-d==o
        rows[y]=[v/a*100 for v in [g,o,s,d]]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'test'
        shutil.copytree(package,root)
        def run(*cmd):
            return subprocess.check_output([sys.executable,'-B',*cmd],cwd=root,text=True).strip()
        run('scripts/self_test.py')
        shutil.copytree(hd,root/'inputs'/hd.name)
        checks={}
        for case in [hd.name,'independent-HD']:
            output=paths/case
            checks[case]=run('scripts/check.py','inputs/HD-2022-2023/case.json',str(output),'--require-baseline')
            for r in read(output/'metrics.csv'):
                y=int(r['fy'])
                assert [float(r[k]) for k in ['gross_margin_pct','operating_margin_pct']]==[round(x,2) for x in rows[y][:2]]
    delta=[v-u for u,v in zip(rows[2022],rows[2023])]
    return dict(package_files=7,self_test='pass',rechecks=checks,operating_margin_change_pp=delta[1],
                gross_margin_change_pp=delta[0],sga_ratio_change_pp=delta[2],da_ratio_change_pp=delta[3],sga_arithmetic_share=-delta[2]/delta[1])

def verify(project,lab):
    if not __debug__:raise RuntimeError("Assertions are required")
    return dict(repricing=fit(project,lab),statistics=score_checks(lab),selection=queues(project,lab),reuse=watchlist(project))
if __name__=='__main__':
    folder=Path(__file__).resolve().parents[1]
    print(json.dumps(verify(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else folder.parents[1],Path(sys.argv[2]).resolve() if len(sys.argv)>2 else folder),indent=2))

