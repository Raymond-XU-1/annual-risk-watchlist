"""Join the historical case viewer, watchlists, triage, re-reading and price studies by filing."""
from ledger import *
from collections import defaultdict
from statistics import fmean
from replay import B,TALK
from datetime import date
lab=POST/'evidence_lab'
desk=POST/'decision_study'
review=HERE/'review'
cost=POST/'volatility_review/output/corrected_cost'
fresh=POST/'djia30_review/IEDA4000H_Experiments/fresh'
drivers='policy legal operations commercial macro technology'.split()
def path(f):
    assert f.is_file(),f
    return f.relative_to(P).as_posix()
def pick(r,keys):return {k:r[k] for k in keys.split()}
def index(file,field='case'):
    z=rows(file);d={s[field]:s for s in z};assert len(z)==len(d),file
    return d
def same(a,b,tag=''):
    assert abs(float(a)-float(b))<1e-9,(a,b,tag)
def sha(q):return hashlib.sha256(q.encode()).hexdigest()
def source(row,local=None,fy=''):
    assert row['url'].startswith('https://www.sec.gov/'),row
    return dict(filed=row['filed'],link=row['url'],text=path(local) if local else '',fy=fy)
def sections(data):
    docs=index(lab/'inputs/sources.csv','document')
    assert digest(lab/'inputs/sources.csv')==digest(fresh.parent/'inputs/sources.csv')
    assert len(docs)==150 and Counter(s['source'] for s in docs.values())=={'original':125,'recovered':25}
    for s in docs.values():assert digest(P/s['file'])==s['text_sha256']
    old=index(B/'programme_cases.csv')
    fy=index(F/'inputs/sources.csv','ticker')
    for s in fy.values():assert digest(P/s['prior_file'])==s['prior_sha'] and digest(F/s['new_file'])==s['sha256']
    feb=index(T/'inputs/screens.csv');ext=index(T/'inputs/sources.csv','id')
    off=index(E/'inputs/offcycle.csv');later=index(E/'inputs/source_audit.csv','id')
    code=defaultdict(list)
    for r in rows(E/'inputs/legacy_coding.csv'):code[r['case']].append(r)
    z=index(E/'output/filings.csv');stats=Counter();corrections=[]
    assert len(z)==186 and len(set(r['ticker'] for r in z.values()))==87
    assert set(old)-set(z)=={'JNJ-2022-2023'} and len(old)==120
    assert Counter(r['cohort'] for r in z.values())==dict(Dow=119,FY26=10,Feb=30,Offcycle=27)
    assert Counter(r['label'] for r in z.values())==dict(yes=73,no=86,review=27)
    for k,r in z.items():
        t=r['ticker'];g=r['cohort'];group=code.get(k,[])
        if g=='Dow':
            _,a,b=k.split('-');prior,cur=docs[t+'-'+a],docs[t+'-'+b]
            assert old[k]['saved_decision']==r['label']
            folder=P/old[k]['review_folder']
            for tag,doc in zip(('prior_text','later_text'),(prior,cur)):
                if doc['file']!=old[k][tag]:corrections.append(dict(case=k,field=tag,old=old[k][tag],canonical=doc['file']))
            pair=[source(q,P/q['file'],q['issuer_fy_checked']) for q in (prior,cur)]
        elif g=='FY26':
            x=fy[t];assert x['year_for_new_filing']=='2026'
            pair=[source(dict(url=x['prior_url'],filed=x['prior_filed']),P/x['prior_file']),
                  source(dict(url=x['url'],filed=x['current_filed']),F/x['new_file'],'2026')]
            folder=F/'inputs/readings'/t
        elif g=='Feb':
            v=feb[k];pair=[source(ext[j]) for j in (v['prior'],k)]
            candidates=[v]
        else:
            v=off[k];pair=[source(later[t+'-'+j]) for j in 'ab']
            candidates=[dict(v,risk=v['topic'].title(),decision=v['label'])]
            if v['label']=='yes':group=[dict(v,rationale=v['reason_en'])]
        assert pair[0]['filed']<pair[1]['filed']==r['filed'],k
        r['sources']=pair
        if g in ('Dow','FY26'):
            candidates=rows(folder/'candidates.csv')
            texts=[(P/q['text']).read_text() for q in pair]
            if (folder/'review.md').exists():r['reviewLink']=path(folder/'review.md')
            for candidate in candidates:
                for key,s in zip(('earlier_anchor','later_anchor'),texts):
                    assert candidate[key] and candidate[key] in s,(k,key,candidate[key][:32])
                    stats[g+'_anchors']+=1
        positives=[v for v in candidates if v['decision']=='yes']
        assert len(group)==len(positives)==int(r['n_positive']),k
        assert (r['label']=='yes')==bool(group)
        assert max([int(x['stage']) for x in group]+[0])==int(r['stage'])
        assert max([int(x['stage']) for x in group if x['weak']=='0']+[0])==int(r['strict_stage'])
        assert sum(int(x['weak']) for x in group)==int(r['weak'])
        assert any(int(v['amount']) for v in group)==bool(int(r['cash_amount']))
        for a in drivers:assert max([int(x['stage']) for x in group if x['driver']==a]+[0])==int(r[a])
        for q,v in zip(positives,group):
            if g!='Offcycle':assert sha(q['earlier_anchor'])==v['prior_sha256'] and sha(q['later_anchor'])==v['later_sha256'],k
            q['coding']=pick(v,'driver stage amount weak rationale')
            stats['coded_events']+=1
        r['passages']=[dict(pick(v,'risk decision earlier_anchor later_anchor reason_en'),coding=v.get('coding')) for v in candidates]
    assert stats['coded_events']==86 and stats['Dow_anchors']==738
    data['cases']=z;data['sourceCounts']=dict(stats)
    data['corrections']=corrections
    data['excluded']=[dict(case='JNJ-2022-2023',why='728 days between fiscal period ends',link=path(P/old['JNJ-2022-2023']['review_folder']/'candidates.csv')),
                      dict(case='HD@2026-03-18',why='Issuer fiscal 2025. Calendar control only',link=path(F/'inputs/readings/HD/candidates.csv'))]
def watchlists(data):
    d={}
    for f in sorted((P/'analyst').glob('*-20??-20??.json')):
        info=json.loads(f.read_text());t,prior,cur=f.stem.split('-')
        folder=P/'workswarm/runs'/(f.stem+'-watchlist')
        assert info['current']==int(cur)
        day=info['filings'][cur]['filed'] if 'filings' in info else json.loads((P/'batch/filings.json').read_text())[t+'-'+cur]['filed']
        d[f.stem]=(t,day,folder)
    d['HD-2022-2023']=('HD','2024-03-13',fresh/'runs/HD-2022-2023')
    assert rows(d['HD-2022-2023'][2]/'metrics.csv')==rows(fresh/'runs/independent-HD/metrics.csv')
    source=rows(POST/'fresh_run/inputs/HD-2022-2023/kpis.csv')
    assert len(source)==2 and [int(s['fy']) for s in source]==[2022,2023]
    for entry in source:
        yr,sales,gp,oi=(int(entry[f]) for f in ['fy','net_sales','gross_profit','operating_income'])
        row=rows(d['HD-2022-2023'][2]/'metrics.csv')[yr-2022]
        for v,col in [(gp,'gross_margin_pct'),(oi,'operating_margin_pct')]:same(round(100*v/sales,2),row[col])
    data['watch']={}
    for k,(t,day,f) in d.items():
        matches=[v for v in data['cases'].values() if (v['ticker'],v['filed'])==(t,day)]
        if k.endswith('2021'):assert not matches
        else:
            assert len(matches)==1,k
            matches[0]['watch']=k
        data['watch'][k]=dict(metrics=rows(f/'metrics.csv'),items=rows(f/'watchlist.csv'),link=path(f/'review.md'),
                              baseline=path(f/'item1a_only.md') if (f/'item1a_only.md').exists() else '',filed=day)
    assert len(data['watch'])==5
def triage(data):
    table=index(cost/'reading_cost_cases.csv')
    assignments=rows(cost/'budget_assignments.csv')
    z=rows(cost/'budget_checks.csv')
    assert len(table)==49 and sum(r['label']=='yes' for r in table.values())==20
    for k,r in table.items():
        c=data['cases'][k]
        assert c['filed']==r['filed'] and c['label']==r['label']
    views=[]
    for r in z:
        if r['judgment']!='label' or r['capacity_pct']!='40':continue
        q=[a for a in assignments if a['mode']==r['mode'] and a['method']==r['method']]
        assert len(q)==len(set(a['case'] for a in q))==int(r['selected'])
        for a in q:
            ref=table[a['case']]
            assert ref['label']==a['label'] and ref['filed']==a['filed'] and ref['words_in_two_extracts']==a['words']
            assert 0<=(date.fromisoformat(a['assigned'])-date.fromisoformat(a['filed'])).days<=7
        assert sum(int(a['words']) for a in q)==int(r['words_used'])<=int(r['word_cap'] or 10**9)
        assert sum(a['label']=='yes' for a in q)==int(r['yes'])
        assert sum(a['label']=='review' for a in q)==int(r['unresolved'])
        same(r['precision'],int(r['yes'])/len(q));same(r['recall'],int(r['yes'])/20)
        # Verify each daily capacity, not just the final cap.
        for day in {x['assigned'] for x in q}:
            available=[a for a in table.values() if a['filed']<=day]
            selected=[a for a in q if a['assigned']<=day]
            if r['mode']!='slots_only':assert sum(int(a['words']) for a in selected)*5<=2*sum(int(a['words_in_two_extracts']) for a in available)
            if r['mode']!='words_only':assert len(selected)<=(2*len(available)+2)//5
        views.append(dict(r,picks=q))
    assert len(views)==21
    data['triage']=views

