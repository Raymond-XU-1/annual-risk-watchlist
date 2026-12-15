"""Correct the optional reading-cost diagnostic. Do not change historical labels or release files."""
from files import *
import sys,shutil

def run(p,out,src):
    out.mkdir()
    lab=location(p)
    sys.path.insert(0,str(lab/'src'))
    import limit
    before=read(lab/'output/reading_cost_cases.csv')
    fixed=[];logs=[]
    for prev in before:
        k=prev['case']
        pair=documents(src,k)
        wc=sum(len(x['body'].split()) for x in pair)
        fixed.append(dict(prev,words_in_two_extracts=wc))
        logs.append(dict(case=k,old_count=prev['words_in_two_extracts'],corrected_count=wc,delta=wc-int(prev['words_in_two_extracts']),
            prior=pair[0]['file'],later=pair[1]['file']))
    assert sum(bool(r['delta']) for r in logs)==10
    write(out/'cost_reconciliation.csv',logs)
    write(out/'reading_cost_cases.csv',fixed)
    shutil.copyfile(lab/'output/queue_cases.csv',out/'queue_cases.csv')
    return limit.run(p,out)
if __name__=='__main__':
    p=Path(sys.argv[1]);print(run(p,Path(sys.argv[2]),texts(p)))

