"""Independent evidence pass by the same assistant, with prior exposure. No price inputs."""
from files import *
from collections import Counter
import re,io,sys,contextlib,runpy

def review(project,folder,src):
    out=folder/'adjudications';out.mkdir(parents=True)
    e=location(project)
    index=keyed(project/'batch/results/programme_cases.csv')
    older=keyed(e/'output/judgments.csv')
    extra=read(e/'review/evidence.csv')
    trial=keyed(e/'output/exception_review.csv')
    flow=keyed(project/'post_presentation/djia30_review/IEDA4000H_Experiments/inputs/flow.csv')
    expected={k for k,t in older.items() if t['unanimous']=='0'}|{k for k,t in flow.items() if t['label']=='review'}|{'HD-2023-2024','KO-2022-2023'}
    with (HERE/'issues.psv').open() as f:issues=list(csv.DictReader(f,delimiter='|'))
    assert len(expected)==22 and {t['case'] for t in issues}==expected
    check=runpy.run_path(str(project/'skills/filing-risk-review/check_evidence.py'))['check']
    details=[];log=[]
    def passage(t,keyword):
        loc=t.index(keyword)
        start=max(t.rfind('\n',0,loc),t.rfind('. ',0,loc))+1
        fragment=t[start:].lstrip()
        end=fragment.find('. ',fragment.find(keyword)+len(keyword))
        return fragment[:min(end+1 if end!=-1 else len(fragment),fragment.find('\n') if '\n' in fragment else len(fragment))]
    for case in sorted(expected):
        a,b=documents(src,case);s,t=a['body'],b['body']
        original=read(project/index[case]['review_folder']/'candidates.csv')
        for r in original:assert r['earlier_anchor'] in s and r['later_anchor'] in t
        candidates={str(i):v for i,v in enumerate(original)}
        candidates.update({'e'+str(i):v for i,v in enumerate([z for z in extra if z['case']==case])})
        if case in trial:
            z=trial[case];candidates['x']=dict(earlier_anchor=z['earlier_quote'],later_anchor=z['later_quote'])
        audit=[]
        for r in (it for it in issues if it['case']==case):
            q=r['source']
            if q=='play':u,v=passage(s,'will determine remedies'),passage(t,'remedies decision in October')
            elif q=='drug':
                def clause(doc):
                    j=doc.index('government set price becoming effective')
                    return doc[doc.rindex('HHS selected',0,j):doc.index('2026.',j)+5]
                u,v=clause(s),clause(t)
            elif q=='rates':u,v=passage(s,'raised interest rates'),passage(t,'environment that persisted throughout fiscal')
            elif q=='food':
                u,v=candidates['e0']['earlier_anchor'],candidates['e0']['later_anchor']
                v=t[t.index(v):t.index('E. coli',t.index(v))+len('E. coli')]
                v=t[t.index(v):t.index('.',t.index('October 2024',t.index(v)))+1]
            else:u,v=candidates[q]['earlier_anchor'],candidates[q]['later_anchor']
            assert u and v and u in s and v in t,(case,q)
            item=dict(risk=r['risk'],decision=r['decision'],earlier_anchor=u,later_anchor=v,reason_en=r['reason'])
            audit.append(item)
            details.append(dict(case=case,rule=r['rules'],prior_line=s.count('\n',0,s.index(u))+1,later_line=t.count('\n',0,t.index(v))+1,
              term=r['search'],prior_hits=s.lower().count(r['search'].lower()),later_hits=t.lower().count(r['search'].lower()),**item))
        decision=next(z for z in ['yes','review','no'] if any(w['decision']==z for w in audit))
        old=flow[case]['label'];sec=older.get(case,{})
        f=out/case;f.mkdir()
        write(f/'candidates.csv',audit);(f/'filing_decision.txt').write_text(decision+'\n')
        lines=[f'# {case} | Evidence review',f'[Earlier filing]({a["url"]}) {a["filed"]} / [Later filing]({b["url"]}) {b["filed"]}',
               'AI adjudication with prior exposure. The original file is preserved. Both source hashes and original anchors were checked. This pass inspects disputed consequences in context. It cannot prove the absence of every other event.',
               'Original judgment **'+old+'**. Sensitivity judgment **'+decision+'**.']
        for z in [v for v in details if v['case']==case]:
            lines.extend(['## '+z['risk']+' / '+z['decision'].upper(),z['rule']+' — '+z['reason_en'],
               'Earlier, line '+str(z['prior_line'])+'\n\n> '+z['earlier_anchor'],'Later, line '+str(z['later_line'])+'\n\n> '+z['later_anchor'],
               'Exact search (case insensitive) for “'+z['term']+'” matched '+str(z['prior_hits'])+' earlier and '+str(z['later_hits'])+' later. A search is a navigation aid.'])
        (f/'review.md').write_text('\n\n'.join(lines)+'\n')
        val=io.StringIO()
        with contextlib.redirect_stdout(val):check(project/a['file'],project/b['file'],f)
        (f/'check.log').write_text(val.getvalue())
        log.append(dict(case=case,first=old,second=sec.get('second',''),third=sec.get('third',''),alternative=decision,
             changed=int(old!=decision),issues=len(audit),original_rows_checked=len(original),main=next(z['risk'] for z in audit if z['decision']==decision),
             prior_filed=a['filed'],later_filed=b['filed'],check=val.getvalue().splitlines()[0]))
    write(folder/'adjudication.csv',log)
    write(folder/'evidence.csv',details)
    return dict(cases=len(log),issues=len(details),anchors=2*len(details),original_anchors=2*sum(x['original_rows_checked'] for x in log),decisions=dict(Counter(x['alternative'] for x in log)),changes=sum(r['changed'] for r in log))
if __name__=='__main__':
    p=Path(sys.argv[1]);print(review(p,Path(sys.argv[2]),texts(p)))

