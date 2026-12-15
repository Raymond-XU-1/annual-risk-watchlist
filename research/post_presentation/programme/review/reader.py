"""Build an answer-free private reader. Check a returned file without changing the study."""
from sources import *
import sys,datetime, tempfile,os
root=Path(__file__).parent
fout=root/'Private second reading.html'
drivers='policy technology macro legal commercial operations'.split()
def stems():
    cases=[]
    for t,k,a,b,z in pairs():
        cases.append(dict(key=k,ticker=t,prior=a,current=b,old=z[0].read_text(encoding='utf-8-sig'),new=z[1].read_text(encoding='utf-8-sig'),
                          stamp=sha(b''.join(f.read_bytes() for f in z))))
    assert len(cases)==16
    return sorted(cases,key=lambda x:x['ticker'])
def build(check=False):
    js=json.dumps(stems(),ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    rules=json.loads((packet/'rubric.json').read_text())['rules']
    html=(root/'reader_template.html').read_text().replace('__ITEMS__',js).replace('__RUBRIC__',json.dumps([s['text'] for s in rules]).replace('<',r'\u003c'))
    if check:
        if fout.read_text()!=html:raise ValueError('Stale private reader.')
    else:fout.write_text(html)
def compare(file,out):
    if out.exists():raise FileExistsError(out)
    received=json.loads(file.read_bytes())
    if received['reviewer'] not in ('human','ai','assisted'):raise ValueError('Specify reviewer type.')
    if not str(received.get('reviewedOn','')).strip():raise ValueError('Missing review date.')
    datetime.date.fromisoformat(received['reviewedOn'])
    data=received['items'];originals={x['key']:x for x in stems()}
    if not data or not set(data)<=set(originals):raise ValueError('No valid case IDs.')
    for k,v in data.items():
        z=originals[k]
        if v['stamp']!=z['stamp']:raise ValueError(k+' wrong input version')
        if v['decision'] not in ['yes','no','review']:raise ValueError(k+' decision')
        for part in ['old','new']:
            if not v[part].strip() or v[part] not in z[part]:raise ValueError(k+' quote mismatch in '+part)
        if not all(v[key].strip() for key in ['reason','search','metric']):raise ValueError(k+' incomplete justification')
        if v['decision']=='yes':
            if v['driver'] not in drivers or v['stage'] not in ['1','2','3']:raise ValueError(k+' stage or type')
        elif v['stage']!='0' or v['driver']:raise ValueError(k+' non-affirmative coding')
    labels={q['case']:q for q in read(root/'comparison/comparison.csv')}
    comparisons=[dict(key=k,submitted=v['decision'],primary=labels[k]['original'],second_ai=labels[k]['second']) for k,v in data.items()]
    scores={}
    for name in ('primary','second_ai'):
        n=len(data)
        observed=sum(q['submitted']==q[name] for q in comparisons)/n
        expected=sum(sum(q['submitted']==t for q in comparisons)*sum(q[name]==t for q in comparisons) for t in ['yes','no','review'])/n**2
        scores[name]=dict(agreement=observed,kappa=(observed-expected)/(1-expected) if expected<1 else None)
    result=dict(source_sha256=sha(file.read_bytes()),self_reported_type=received['reviewer'],date=received['reviewedOn'],
          caveat='Self-reported provenance. Exact quotes do not establish correct judgment.',n=len(data),out_of=len(originals),
          comparisons=comparisons,scores=scores)
    with out.open('x') as h:json.dump(result,h,indent=2)
if __name__=='__main__':
    if not __debug__:raise SystemExit('Enable checks.')
    if len(sys.argv)==1:build()
    elif sys.argv[1:]==['--check']:build(True)
    elif len(sys.argv)==3:compare(Path(sys.argv[1]),Path(sys.argv[2]))
    else:raise SystemExit('reader.py [--check | RETURNED.json NEW_COMPARISON.json]')

