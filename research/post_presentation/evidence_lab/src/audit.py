"""Small, explicitly post-hoc sensitivity study. It never edits original review files."""
import re,numpy as np
from pathlib import Path
from features import by
from read_pairs import dump,table,root,digest
from adjustments import FAMILIES,run as adjust
from markets import stack
from metrics import stats
from contest import CUT


# The input contains annotations and passages. Supply it locally.
from pathlib import Path as _InputPath
import json as _input_json
import os as _env
EXAMPLES = _input_json.loads((_InputPath(_env.environ['WATCHLIST_ANNOTATIONS']) / 'audit_EXAMPLES.json').read_text(encoding='utf-8'))

def quotes(project,inputs,out):
    text=by(table(inputs/'sources.csv'),'document')
    leads=table(inputs/'omission_leads.csv')
    def source(k):
        info=text[k]; doc=project/info['file']
        assert digest(doc.read_bytes())==info['text_sha256']
        return doc.read_text(encoding='utf8'),info
    records=[]
    for case,(x,y,reason,kpi,scenario) in EXAMPLES.items():
        t,a,b=case.split('-')
        aa,meta1=source(t+'-'+a);bb,meta2=source(t+'-'+b)
        assert x in aa and y in bb,case
        found=[i for i,r in enumerate(leads,1) if r['case']==case]
        assert found
        records.append(dict(case=case,scenario=scenario,first_lead_rank=min(found),
            earlier_date=meta1['filed'],later_date=meta2['filed'],earlier_line=aa[:aa.index(x)].count('\n')+1,
            later_line=bb[:bb.index(y)].count('\n')+1,earlier_quote=x,later_quote=y,
            reason=reason,monitor=kpi,earlier_link=meta1['url'],later_link=meta2['url'],position=1-bb.index(y)/len(bb)))
    dump(out/'exception_review.csv',records)
    return records

def run(project,inputs,out,rows,seeds):
    import disclosures as dis
    import experiment as exp
    examples=quotes(project,inputs,out)
    amended=[dict(v) for v in rows]
    for e in examples:
        r=next(x for x in amended if x['case']==e['case'])
        assert r['first']=='no'
        if e['scenario']=='no':continue
        x,y=e['earlier_quote'],e['later_quote']
        # Use the containing sentences for lexical tests, preserving the short anchors above.
        meta=by(table(inputs/'sources.csv'),'document')
        t,a,b=r['case'].split('-')
        def sentence(key,phrase):
            txt=(project/meta[key]['file']).read_text()
            return next((s for ln in txt.splitlines() for s in re.split(r'(?<=[.?!])\s+(?=[A-Z])',ln) if phrase in s),phrase)
        x,y=sentence(t+'-'+a,x),sentence(t+'-'+b,y)
        fin=int(bool(exp.TERMS.search(y)))
        prior=int(bool(dis.cond.search(x) and not dis.hard.search(x)))
        r.update(yes=1,unresolved=0,fin=fin,amount=int(bool(re.search(r'[$€£]\s*\d|\d+(\.\d+)?\s*(million|billion|thousand|%)',y,re.I))),
            prior=prior,qualified=int(fin and prior),position=e['position'],hard=int(bool(dis.hard.search(y))),
            adverse=int(bool(re.search(r'\b(loss(es)?|costs?|declin\w*|lower|decreas\w+|harm\w*|advers\w*|reduc\w*|negativ\w*|expens\w*|impair\w*|penalt\w*|charg\w*)\b',y,re.I))))
    tests=[];indices=[i for i,r in enumerate(rows) if r['filed']>=CUT]
    fore=table(out/'later_predictions.csv')
    for h in ('short','medium','update'):
        pred=[r for r in fore if r['task']==h]
        assert [r['case'] for r in pred]==[rows[j]['case'] for j in indices]
        y=stack(rows,'short' if h=='short' else 'medium')
        ref=np.zeros(len(y)) if h=='short' else stack(rows,'fv63')
        # Recreate the old price forecast for development and later cases.
        import forecasting
        z=[dict(x) for x in rows]
        from tableio import typed
        forecasting.market(z,typed(project/'post_presentation/decision_study/data/grid.csv'))
        base=stack(z,'refresh' if h=='update' else 'p_'+h)
        assert np.max(abs(base[indices]-stack(pred,'incumbent')))<1e-9
        FAMILIES['label']=[['yes','unresolved']]*4
        ag=np.array(seeds[h]['locked_agent'])
        comb=np.array(seeds[h]['locked_combined'])
        def fit(data,nm,mem):
            _,b,_=adjust(data,h,y,base,nm)
            return b[indices][:,mem].mean(1)
        allpred={'price':base[indices],'label_only':fit(rows,'label',ag),'agent':fit(rows,'agent',ag),
                 'text_matched':fit(rows,'text',comb),'combined':fit(rows,'combined',comb),
                 'agent_4_changes':fit(amended,'agent',ag),'combined_4_changes':fit(amended,'combined',comb)}
        del FAMILIES['label']
        for nm in ['agent','combined']:
            assert np.max(abs(allpred[nm]-stack(pred,'locked_'+nm)))<1e-9
        for name,val in allpred.items():
            tests.append(dict(task=h,scenario=name,**stats(y[indices],val,ref[indices])))
    dump(out/'evidence_effect.csv',tests)
    return dict(original_changed=0,scenario_changes=4,reviewed_examples=5,checked_anchors=10)

