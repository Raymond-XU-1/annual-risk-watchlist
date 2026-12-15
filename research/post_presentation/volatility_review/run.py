"""Reproduce the local study offline. Always use a new destination."""
import os,sys,argparse,json
from pathlib import Path
sys.dont_write_bytecode=True
for key in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'src'))
import files,review,fit,placebo,metrics_2b,follow,robust,repair_cost

def replay(p,out):
    if not __debug__:raise RuntimeError('Run without -O. The data checks are mandatory.')
    out.mkdir(exist_ok=False,parents=True)
    src=files.texts(p)
    result={'verified_sources':len(src),'evidence':review.review(p,out,src)}
    locks={'adjudication.csv':'ab64368fd16fb2ab7c5a7e2f41362187c596cb81d06625221e1b72349cb148d7',
           'evidence.csv':'9533d071bd8abd8c8674d2702eb8b9c3c1f79fc6dff201e6000abcf6c7d83843'}
    assert all(files.sha(out/n)==h for n,h in locks.items())
    print('Evidence records match the earlier freeze.',flush=True)
    result['predictions']=fit.execute(p,out)
    result['metrics']=metrics_2b.main(out)
    rows,grid=fit.prepare(p,out)
    result['placebo']=placebo.run(rows,grid,out)
    import quote_control
    result['quote_tests']=quote_control.run(rows,grid,out)
    result['follow_up']=follow.run(p,rows,grid,out)
    import ablation
    result['quote_ablation']=ablation.run(rows,grid,out)
    result['sensitivity']=robust.effects(out)
    result['new_price_diagnostic']=robust.future_price_check(p,rows,grid,out)
    import worksheet
    result['worksheet']=worksheet.make(p,out,src)
    result['cost']=repair_cost.run(p,out/'corrected_cost',src)
    result['option_inputs']={a.name:files.sha(a) for a in sorted((root/'local_inputs').glob('*.csv'))}
    result['tables']={a.name:files.sha(a) for a in sorted((p/'post_presentation/decision_study/data').glob('*.csv'))}
    result['price_history']={n:files.sha(p/'research/local_inputs'/n) for n in sorted({r['source'] for r in rows+grid}|{'sessions.csv','SPY.csv'})}
    (out/'checks.json').write_text(json.dumps(result,indent=2,default=lambda x:x.item())+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['price_history','option_inputs','tables']},indent=2,default=lambda x:x.item()))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('new_directory',type=Path)
    parser.add_argument('--project',type=Path,default=root.parents[1])
    a=parser.parse_args()
    replay(a.project.resolve(),a.new_directory.resolve())

