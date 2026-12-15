"""Re-evaluate fixed predictions. This does not create an independent holdout."""
import argparse
from pathlib import Path
import numpy as np
from study import read,save,require
import uncertainty


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study',type=Path)
    parser.add_argument('--family',action='store_true',help='Run the full specification search correction on the historical panel')
    opt=parser.parse_args()
    rows=read(opt.study/'forecasts.csv')
    result=[]
    for h,base,model in [('short','old_D','win126'),('medium','old_B','multi')]:
        pool=[dict(x,quarter=x['filed'][:4]+'Q'+str((int(x['filed'][5:7])+2)//3)) for x in rows if x['window']==h]
        for period,q in [('all',pool),('from_2025',[r for r in pool if r['filed']>='2025'])]:
            require(len(set(r['ticker'] for r in q))>=2,'Need more than one issuer per sample')
            for a,b in [(base,model+'_event20'),(model,model+'_event20'),('old_B','old_D')]:
                result.append(dict(window=h,period=period,**uncertainty.compute(q,a,b)))
    save(opt.study/'paired_checks.csv',result)
    if opt.family:
        require(len(rows)==193,'The family analysis is calibrated to the historical panel')
        uncertainty.rng=np.random.default_rng(63530)
        uncertainty.forecasts(opt.study)
    print('Checked',len(result),'comparisons by issuer, quarter and omitted year.')


if __name__=='__main__':
    main()
