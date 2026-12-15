"""Rebuild into a temporary directory. Never modify frozen research results."""
import argparse,sys,subprocess,csv,math,json,tempfile
from pathlib import Path
from ledger import P,POST,E,F,T,HERE,write,rows,digest,run
B=P/'batch/results'
TALK=B/'agent_evidence_20261123'
def compare(src,dest):
    if digest(src)==digest(dest):return 'identical',0
    def diff(a,b):
        if a==b:return 0
        if isinstance(a,dict):
            assert a.keys()==b.keys()
            return max(diff(a[k],b[k]) for k in a)
        if isinstance(a,list):return max(diff(x,y) for x,y in zip(a,b,strict=True))
        x=abs(float(a)-float(b))
        assert math.isfinite(x) and x<1e-9,(src,a,b)
        return x
    if src.suffix=='.csv':
        def matrix(f):
            with f.open(newline='',encoding='utf-8-sig') as h:return list(csv.reader(h))
        return 'within tolerance',diff(matrix(src),matrix(dest))
    if src.suffix=='.json':
        return 'within tolerance',diff(json.loads(src.read_text()),json.loads(dest.read_text()))
    raise ValueError('Changed '+str(src))
def paths():
    return {'legacy':B,'fresh/talk':TALK,'fresh/decision_full':POST/'decision_study/output',
        **{'fresh/'+n:POST/n/'output' for n in ['volatility_review','fy2026_validation','forecast_transfer','risk_extensions']},
        'review':HERE/'review/comparison','stress':HERE/'review/stress','windows':HERE/'windows'}
def reproduce(tmp):
    def job(*cmd):
        subprocess.run([sys.executable,'-B',*cmd],cwd=P,check=True)
    job('-c','import sys,pathlib;sys.path.insert(0,"batch");from run_programme import refresh;p=pathlib.Path(sys.argv[1]);p.mkdir();refresh(p)',tmp/'legacy')
    (tmp/'fresh/talk').mkdir(parents=True)
    job(TALK/'experiment.py','--project',P,'--output',tmp/'fresh/talk')
    job(POST/'djia30_review/check_review.py')
    job(POST/'decision_study/run.py',tmp/'fresh/decision_full','--archive',P)
    for name in ('volatility_review','fy2026_validation','forecast_transfer','risk_extensions'):
        job(POST/name/'run.py',tmp/'fresh'/name)
    job(HERE/'review/compare.py',tmp/'review')
    job(HERE/'review/stress.py',tmp/'stress')
    run(tmp/'windows')
def match(tmp):
    checks=[]
    for name,base in paths().items():
        d=tmp/name
        items={z.relative_to(d) for z in d.rglob('*') if z.is_file() and z.name!='.DS_Store'}
        assert items,name
        if name not in ('fresh/talk','legacy'):
            expected={z.relative_to(base) for z in base.rglob('*') if z.is_file() and z.name!='.DS_Store'}
            assert items==expected,(name,items^expected)
        else:assert len(items)==(16 if name=='legacy' else 3),(name,len(items))
        for rel in sorted(items):
            src=base/rel
            if rel.name=='Filing Risk Review.html':
                src=P/'November Filing Risk Review.html'
                if not src.exists():src=P/rel
            kind,tol=compare(src,d/rel)
            checks.append(dict(study=name.split('/')[-1],source=src.relative_to(P).as_posix(),snapshot_sha256=digest(src),
                               match=kind,max_abs_diff=tol))
    print('Verified',len(checks),'files. Max difference',max(x['max_abs_diff'] for x in checks))
    return checks
def raw(extracts):
    subprocess.run([sys.executable,'-B',T/'src/recheck_sections.py',P],cwd=P,check=True)
    sys.path.insert(0,str(E/'src'))
    from recheck2b import verify_sources
    assert verify_sources(extracts)==54
    records=[]
    for name in ('sources','matched_cache','eligibility','text','screens'):
        f=T/'inputs'/(name+'.csv')
        records.append(dict(check='Re-extracted cached archive',source=f.relative_to(P),sha256=digest(f),units=len(rows(f))))
    for name in ('source_audit','offcycle'):
        f=E/'inputs'/(name+'.csv')
        records.append(dict(check='Matched 54 section hashes and exact offsets',source=f.relative_to(P),sha256=digest(f),units=len(rows(f))))
    return records
def main():
    if not __debug__:raise RuntimeError('Checks require unoptimized Python.')
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--sections',type=Path,help='Directory with 54 original normalized section snapshots. Also needs the local archive.')
    a.add_argument('--save',action='store_true',help='Record verified hashes after a successful check.')
    args=a.parse_args()
    with tempfile.TemporaryDirectory() as t:
        reproduce(Path(t));recs=match(Path(t))
        rec=raw(args.sections) if args.sections else None
        if args.save:
            write(HERE/'validation/replays.csv',recs)
            if rec:write(HERE/'validation/section_checks.csv',rec)
if __name__=='__main__':main()

