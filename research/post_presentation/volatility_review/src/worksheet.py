"""Create an empty local worksheet from source text. Score only separately supplied, saved entries."""
from files import *
import sys,random,argparse,runpy
from collections import Counter
VERSION='ieda4000h-22-source-only-20261213-v1'
def selection(out):
    ids=sorted(keyed(out/'adjudication.csv'))
    assert len(ids)==22
    random.Random(1312).shuffle(ids)
    return {f'R{n:02}':case for n,case in enumerate(ids,1)}

def make(p,out,src):
    data={};cases=[]
    for uid,k in selection(out).items():
        t,a,b=k.split('-')
        old=t+'-'+a;new=t+'-'+b
        for doc in [old,new]:data[doc]=src[doc]['body']
        cases.append(dict(id=uid,case=k,earlier=old,later=new,first=src[old]['filed'],second=src[new]['filed'],
                     link1=src[old]['url'],link2=src[new]['url']))
    template=(p/'post_presentation/decision_study/src/review.html').read_text()
    replace={'A preselected sample of 24 annual comparisons.':'22 selected difficult cases. Apply the same decision standard to every case.',
        'ieda4000h-review-20261213-v1':VERSION,'IEDA4000H_review.json':'IEDA4000H_22_source_review.json',
        ' / 24 checked':' / 22 checked','Evidence Review':'Filing Review',
        'Record your search terms and reasoning.':'Check whether any new requirement was in force on the filing date. Record your search terms and reasoning.'}
    for a,b in replace.items():
        assert a in template,a
        template=template.replace(a,b)
    payload=json.dumps(dict(text=data,records=cases),ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    assert template.count('/*DATA*/')==1 and not any(x in payload for x in ('"alternative":','"verdict":','"original":','"price":'))
    (out/'Filing Review.html').write_text(template.replace('/*DATA*/',payload))
    return dict(cases=len(cases),source_documents=len(data),saved_responses=0)

def score(p,out,doc):
    if doc.get('version')!=VERSION:raise ValueError('Choose a JSON export from the 22-case form')
    archive=texts(p);pairs=selection(out);records=keyed(out/'adjudication.csv')
    seen=set();valid=[]
    for x in doc['records']:
        if not x.get('saved'):continue
        uid=x['id'];case=x['case']
        if pairs.get(uid)!=case or uid in seen:raise ValueError('Duplicate or incorrect case')
        seen.add(uid)
        if x['verdict'] not in ('yes','no','review') or x['seen'] not in ('yes','no','unsure') or not x['why'].strip():
            raise ValueError('Incomplete entry for '+uid)
        for j,src in enumerate(documents(archive,case)):
            q=x['quote'+str(j)].strip()
            if not q or q not in src['body']:raise ValueError('Passage mismatch for '+uid)
        valid.append(dict(id=uid,human=x['verdict'],exposure=x['seen'],first=records[case]['first'],alternative=records[case]['alternative']))
    if not valid:raise ValueError('No saved decisions to score')
    folder=p/'post_presentation/decision_study/src'
    sys.path.insert(0,str(folder))
    compare=runpy.run_path(str(folder/'score_review.py'))['compare']
    return dict(submitted=len(valid),unreviewed=len(pairs)-len(valid),verified_quotes=2*len(valid),
        exposure=dict(Counter(r['exposure'] for r in valid)),
        results={k:{key:compare(group,key) for key in ['first','alternative']} for k,group in [
        ('all',valid),('reports_no_prior_exposure',[x for x in valid if x['exposure']=='no'])]},
        warning='Selected difficult cases only. Agreement is descriptive. The form cannot verify reviewer identity or independence.')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export',type=Path)
    parser.add_argument('--project',type=Path,default=HERE.parents[1])
    parser.add_argument('--output',type=Path,default=HERE/'output')
    args=parser.parse_args()
    print(json.dumps(score(args.project,args.output,json.loads(args.export.read_text())),indent=2))

