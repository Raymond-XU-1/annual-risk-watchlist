"""Build disclosure features from the reviewed archive. Correctly record order even for Review cases."""
from pathlib import Path
from collections import Counter
from statistics import fmean
import re,sys,hashlib,math
from read_pairs import dump,table,digest
def add_paths(project):
    post=project/'post_presentation'
    old=post/'djia30_review/IEDA4000H_Experiments'
    sys.path[:0]=[str(post/'decision_study/src'),str(old/'src'),str(old/'replication')]
    return old
def by(rows,field='case'):return {row[field]:row for row in rows}
def generate(project,out):
    old=add_paths(project)
    from prepare_panel import setup,documents,recalc
    import disclosures as dis
    from tableio import typed,rank
    import attention
    batch,order,exp,_,_=setup(project)
    d=documents(project,out,order)
    assert (out/'sources.csv').read_bytes()==(old/'inputs/sources.csv').read_bytes()
    saved=by(table(old/'inputs/panel.csv'))
    flow=by(table(old/'inputs/flow.csv'))
    reg=by(table(batch/'results/programme_cases.csv'))
    rows=typed(project/'post_presentation/decision_study/data/events.csv')
    items=attention.make_items(rows)
    assert len(rows)==119 and len(items)==111
    values=[];pool=[];flags=[]
    for r in rows:
        key=r['case']
        t,yr,nxt=key.split('-')
        a,b=d[t+'-'+yr],d[t+'-'+nxt]
        n,c,m,k=recalc(a,b,order,exp)
        if n<4:c=0.0  # No usable ordinal evidence with fewer than four common headings.
        if saved[key]['content_order']!='':
            assert abs(c-float(saved[key]['content_order']))<1e-10,key
        ntext,leads=dis.compare(a['text'],b['text'])
        assert all(abs(ntext[k]-r[k])<1e-10 for k in ntext if k in r)
        ca=project/reg[key]['review_folder']/'candidates.csv'
        assert digest(ca.read_bytes())==flow[key]['candidate_sha256']
        candidates=table(ca)
        for v in candidates:assert v['earlier_anchor'] in a['text'] and v['later_anchor'] in b['text']
        anchors=[(v['earlier_anchor'],v['later_anchor']) for v in candidates if v['decision']=='yes']
        assert bool(anchors)==(r['label']=='yes')
        def test(patt):return int(any((patt.search(v) if hasattr(patt,'search') else re.search(patt,v,re.I)) for _,v in anchors))
        fin=test(exp.TERMS)
        assert fin==int(r['anchor'] or 0)
        mon=test(r'[$€£]\s*\d|\d+(\.\d+)?\s*(million|billion|thousand|%)')
        adverse=test(r'\b(loss(es)?|costs?|declin\w*|lower|decreas\w+|harm\w*|advers\w*|reduc\w*|negativ\w*|expens\w*|impair\w*|penalt\w*|charg\w*)\b')
        hard=test(dis.hard)
        prior=int(any(dis.cond.search(u) and not dis.hard.search(u) for u,v in anchors))
        def front(v):return 1-b['text'].find(v)/len(b['text'])
        pos=max([front(v) for u,v in anchors]+[0.])
        early=sum(s*front(v) for s,l,v,*_ in leads[:5])
        tokens=dis.tokens
        z=dict(case=key,order=c,shared=n,early=early,**ntext,yes=int(bool(anchors)),unresolved=int(r['label']=='review'),
               fin=fin,amount=mon,adverse=adverse,prior=prior,hard=hard,position=pos,qualified=int(fin and prior),
               repeated=int(any(v in a['text'] for u,v in anchors)))
        values.append(z)
        # Additional search for omissions. This rule was motivated by the AXP recheck.
        if r['label']=='yes':continue
        for q,line,s,prev_line,prev,sim,past,h,cond,firm,e,money,tr in leads:
            if not re.search(r'\b(paid|accrued|imposed|charged|recorded|incurred|recognized|resulted in|suspended|settled|wrote off|closed|discontinued|have had|had an adverse|have adversely|adversely affected|negatively affected|have been impacted|shut down)\b',s,re.I):continue
            if any(v['later_anchor'] in s or s in v['later_anchor'] for v in candidates):continue
            if not (e or money) or len(tokens(s))<9:continue
            if re.search(r'will|could|may|would|might',s,re.I) and not (money or re.search(r'\b(have|has|had|were|was)\b',s,re.I)):continue
            if any(term in s.lower() for term in ('not had','no material','not been','have not')):continue
            zscore=q+(3 if money else 0)+2*firm+3*bool(re.search(r'penalty|liability|settlement|charge|loss|expenses|suspended|impact on our|affected our|our business|business impact|effect on our',s,re.I))
            flags.append(dict(case=key,old=r['label'],line=line,quote=s,priority=zscore))
    dump(out/'features.csv',values)
    shortlist=[]
    for r in sorted(flags,key=lambda v:-v['priority']):
        if sum(u['case']==r['case'] for u in shortlist)<2:shortlist.append(r)
    dump(out/'omission_leads.csv',shortlist)
    print(len(values),'filing comparisons,',sum(len(x['text']) for x in d.values()),'source characters,',len(shortlist),'follow-up leads.')
if __name__=='__main__':
    out=Path(sys.argv[2]);out.mkdir()
    generate(Path(sys.argv[1]),out)

