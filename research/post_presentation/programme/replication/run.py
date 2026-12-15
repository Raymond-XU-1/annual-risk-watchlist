"""Recompute into temporary storage, then check a snapshot or create a fresh destination."""
from transfer_models import generate
from data import *
import agreement,paired_eval,shutil
def calc(root):
    rec,grid,drop=load()
    write(root/'exclusions.csv',drop)
    votes,loss=agreement.measure(rec,root)
    forecasts,design=generate(rec,grid)
    write(root/'predictions.csv',forecasts)
    numbers,tests,shuffles=paired_eval.paired(rec,forecasts,design,root)
    print('PASS',len(forecasts),'target/origin rows,',len(numbers),'paired contrasts,',len(tests),'external checks and',len(shuffles),'placebos.')
    for x in tests:print(x['task'],x['test'],x['n'],*(round(x[k],4) for k in ('baseline_mae','model_mae','mae_gain','squared_skill','qlike_gain','blocks','block_flip','holm8')))
def run(target=None):
    if target is not None and target.exists():raise FileExistsError(target)
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);calc(root)
        if target is not None:
            shutil.copytree(root,target)
        else:
            from replay import compare
            assert {x.name for x in root.glob('*.csv')}=={x.name for x in OUT.glob('*.csv')}
            for x in root.glob('*.csv'):compare(x,OUT/x.name)
            print('Reproduced the full paired study.')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Enable checks.')
    run(Path(sys.argv[1]) if len(sys.argv)>1 else None)

