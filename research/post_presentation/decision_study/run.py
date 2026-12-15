"""Run the December follow-up in a new output directory."""
from pathlib import Path
import os,sys,argparse,json
for a in ('VECLIB_MAXIMUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):
    os.environ[a]='1'
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
import forecasting, desk, evaluate, validation, attention, time_checks, schedule_checks

def main():
    if not __debug__:raise SystemExit('Enable assertions.')
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args()
    output=args.out
    output.mkdir(parents=True,exist_ok=False)
    attention.run(output)
    rows=forecasting.build(output)
    desk.run(rows,output)
    evaluate.score(rows,output)
    evaluate.budget(rows,output)
    evaluate.review_budget(rows,output)
    result=validation.run(output,args.archive)
    result['timing']=time_checks.run(rows,output)
    result['schedule']=schedule_checks.run(rows,output)
    (output/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Completed',len(rows),'observations from',len({r['ticker'] for r in rows}),'issuers.')
if __name__=='__main__':main()
