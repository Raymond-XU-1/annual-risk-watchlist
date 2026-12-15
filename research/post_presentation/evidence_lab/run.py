"""Rebuild the local evidence audit without changing any existing record."""
from pathlib import Path
import argparse, sys, os, json, shutil
sys.dont_write_bytecode=True
for k in ['VECLIB_MAXIMUM_THREADS','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']:
    os.environ[k]='1'
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'src'))
import features,contest,audit,prioritize,later_market,recheck,timing,impact,control,limit,bundle,view

def main():
    if not __debug__:raise RuntimeError("Use normal Python. Assertions are required.")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path,help='New directory for the replay')
    p.add_argument('--project',type=Path,default=HERE.parents[1])
    args=p.parse_args()
    base=args.project.resolve()
    dst=args.destination.resolve()
    assert (base/'post_presentation/decision_study/data/events.csv').is_file()
    dst.mkdir(exist_ok=False,parents=True)
    inputs=dst/'inputs'
    outputs=dst/'output'
    inputs.mkdir()
    recheck.build(base,dst/'review')
    def manifest(d):return {str(f.relative_to(d)):f.read_bytes() for f in d.rglob('*') if f.is_file() and not f.name.startswith('.')}
    assert manifest(dst/'review')==manifest(HERE/'review')
    features.generate(base,inputs)
    seeds=contest.run(base,inputs,outputs)
    rows,grid,_,_=contest.load(base,inputs)
    results={'priority':prioritize.run(rows,outputs),
        'market':later_market.run(base,rows,grid,seeds,outputs),
        'sensitivity':audit.run(base,inputs,outputs,rows,seeds),
        'timing':timing.run(base,rows,outputs),
        'sensitivity_by_group':impact.run(base,outputs),
        'capacity':limit.run(base,outputs),
        'arithmetic_package':bundle.run(outputs,dst/'review_checks')}
    view.build(base,dst)
    # Local packaging is separate from the numerical study.
    checked=control.verify(base,dst)
    (outputs/'checks.json').write_text(json.dumps(checked,indent=2)+'\n')
    (outputs/'run.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(results,indent=2))
if __name__=='__main__':main()

