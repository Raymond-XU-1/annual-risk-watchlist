"""Replay the private out-of-panel experiment. No network or model calls."""
import sys,argparse,os
from pathlib import Path
sys.dont_write_bytecode=True
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS']:os.environ[k]='1'
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base/'src'))
from models import *
import challengers
def main(p,out):
    out.mkdir(parents=True,exist_ok=False)
    h,c=load(p,out)
    results=dict(originals=len(h),extra=len(c),old_replay=frozen(h,c,out,p))
    choices=challengers.history(h,out)
    results['selection_sha']=sha(out/'model_selection.csv')
    scores=score(h,c,out)
    results['sensitivity']=sensitivity(h,c,out)
    results['challengers']=challengers.external(h,c,choices,out)
    import stress
    results['post_test']=stress.run(p,h,c,out)
    import compare_dates
    compare_dates.run(h,c,out)
    from view import build
    build(out)
    results['evidence_digest']=sha(IN/'evidence_lock.json')
    (out/'checks.json').write_text(json.dumps(results,indent=2,default=lambda z:z.item())+'\n')
    print(json.dumps(results,default=lambda z:z.item()))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--project',type=Path,default=base.parents[1])
    a=parser.parse_args()
    main(a.project.resolve(),a.directory.resolve())

