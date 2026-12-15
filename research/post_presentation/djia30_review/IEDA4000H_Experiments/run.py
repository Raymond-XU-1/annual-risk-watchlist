"""Usage: python3 -B run.py NEW_DIRECTORY. Original data and results are never modified."""
import os,sys,argparse,math,hashlib,csv,json
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
for v in ['OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS']:os.environ[v]='1'
import forecasts,reconcile,uncertainty,challenge,check,prefix_test
import queue_view
def verify_csv(a,b):
 with a.open(encoding='utf-8-sig',newline='') as f,b.open(encoding='utf-8-sig',newline='') as g:
  orig=list(csv.reader(f)); new=list(csv.reader(g))
 if len(orig)!=len(new):raise ValueError(a.name+' length')
 for i,(x,y) in enumerate(zip(orig,new)):
  if len(x)!=len(y):raise ValueError(a.name+' row size')
  for col,(s,t) in enumerate(zip(x,y)):
   if s!=t:
    # Quantiles and resampled p-values can differ across RNG versions.
    bound=2e-8
    if not math.isclose(float(s),float(t),abs_tol=bound,rel_tol=bound):
     raise ValueError((a.name,i,orig[0][col],s,t))
def stamp(p):
 h=hashlib.sha256()
 with p.open(newline='') as f:
  for row in csv.reader(f):
   def tag(s):
    try:return format(round(float(s),6)+0.,'.6f')
    except ValueError:return s
   h.update((json.dumps([tag(x) for x in row],separators=(',',':'))+'\n').encode())
 return h.hexdigest()

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('destination',type=Path)
 p.add_argument('--archive',type=Path,help='Optional path to the original project for raw numerical and evidence checks.')
 args=p.parse_args(); dest=args.destination;dest.mkdir(parents=True,exist_ok=False)
 if not __debug__:raise SystemExit('Run with Python checks enabled.')
 forecasts.run(dest)
 reconcile.run(dest,args.archive)
 uncertainty.forecasts(dest);uncertainty.priority(dest)
 challenge.analyze(dest)
 queue_view.generate(dest,dest/'IEDA4000H_Risk_Queue.html')
 status=check.run(dest,args.archive)
 prefix=prefix_test.test(dest)
 (dest/'independent.json').write_text(json.dumps(status,indent=2)+'\n')
 (dest/'prefix.json').write_text(json.dumps(prefix,indent=2)+'\n')
 print('Independent numerical checks',status['status'],'max difference',status['max_error'])
 print('Past-only perturbation',prefix)
 if args.archive:
  import audit_archive
  audit_archive.run(args.archive,dest)
 print('Comparing generated tables with the saved snapshot.')
 files=sorted((ROOT/'results').glob('*.csv'))
 for a in files:verify_csv(a,dest/a.name)
 assert json.loads((ROOT/'results/agreement.json').read_text())==json.loads((dest/'agreement.json').read_text())
 dig=json.loads((ROOT/'validation/rebuilt_digests.json').read_text())
 for name,digest in dig.items():
  if stamp(dest/name)!=digest:raise ValueError(name+' changed in reconstruction')
 print('PASS |',len(files)+len(dig),'CSV tables, AI agreement, 30 issuers and both rolling windows.')
if __name__=='__main__':main()
