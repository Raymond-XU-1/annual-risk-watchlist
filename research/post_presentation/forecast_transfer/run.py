"""Offline run. Supply a new destination, with the project root as the optional second argument."""
from pathlib import Path
import sys,json,hashlib
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'src'))
from market import get,sha
from forecast import forecasts
from metrics import score
def check():
    for f in ('plan','data'):
        for row in (root/'inputs'/(f+'.sha256')).read_text().splitlines():
            h,file=row.split('  ',1)
            if sha((root/file).read_bytes())!=h:raise ValueError(file)
if __name__=='__main__':
    if sys.flags.optimize:raise SystemExit('Run with assertions enabled.')
    check()
    project=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else root.parents[1]
    out=Path(sys.argv[1]);out.mkdir(exist_ok=False,parents=True)
    h,c,ext,controls,grid,check1=get(project,out)
    p,intervals,check2=forecasts(h,c,ext,controls,grid,out)
    table=score(p,out,intervals)
    from refresh import run as followup
    nnew=followup(project,out,h,c,ext,controls,grid)
    import increment
    increment.run(project,out,h,c,ext,grid)
    import pending
    pending.make(project,out,h,c,ext,grid)
    import vocabulary,checks
    vocabulary.run(project,out,h,c,ext,grid)
    checks.validate(project,out,emit=True)
    import transfer_page
    transfer_page.run(out)
    report=dict(check1,**check2,price_grid=len(grid),train_filings=len(h),transfer_issuers=len(set(r['ticker'] for r in ext)),external_dates=len(ext),price_stress=len(controls),
             external_21=sum(bool(r['end_short']) for r in ext),external_63=sum(bool(r['end_main']) for r in ext),text_pairs=sum('text' in r for r in ext),
             targeted_screens=sum('yes' in r for r in ext),predictions=len(p),comparisons=len(table),new_issuer_dates=nnew)
    (out/'integrity.json').write_text(json.dumps(report,indent=2)+'\n');print(report)
