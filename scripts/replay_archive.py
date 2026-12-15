"""Offline replay for a lawful frozen archive. Copies inputs only to private temporary storage."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, hashlib, json, os, shutil, subprocess, sys

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ('reconcile queue_check diagnose check_cap secondary review_checks price_check '
          'timing_check application_checks queue_ceiling phase_checks policy_audit '
          'author_review tables coverage_check remaining_checks').split()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(source, target):
    """Keep exact private snapshots separate. Run only the distributed Python files."""
    def ignore(folder, names):
        return {n for n in names if n in {'.git', '.venv', '__pycache__', '.DS_Store'}
                or n.startswith('.env') or n.endswith(('.py', '.pyc', '.pyo', '.key', '.pem'))
                or (Path(folder) / n).is_symlink()}
    target.mkdir()
    for name in ('analyst','pilot','batch','post_presentation','research','workswarm','skills','finance',
                 'Paper/analysis','Paper/study','Paper/evidence','Paper/tables','Paper/figures'):
        if (source/name).is_dir():
            shutil.copytree(source/name, target/name, ignore=ignore)
    for name in ('November Filing Risk Review.html','Results Overview.html','Filing Risk Review.html',
                 'Paper/SEC_LINKS.csv'):
        shutil.copyfile(source/name, target/name)
    # Only migrate the exact, documented source changes in the temporary receipt.
    consensus = Path('post_presentation/programme/consensus')
    receipt = target/consensus/'verified.json'
    record = json.loads(receipt.read_text())
    changes = json.loads((ROOT/'scripts/migrations.json').read_text())
    for path, (old, new) in changes.items():
        if record['files'].get(path) != old or digest(ROOT/'research'/consensus/path) != new:
            raise ValueError('Unrecognized script version: ' + path)
        record['files'][path] = new
    receipt.write_text(json.dumps(record, indent=2)+'\n')
    # The explanation field is now read from a local file. Verify both the
    # original code hash and the outer receipt before migrating the code pin.
    rel=consensus.parent/'local_run'
    file=rel/'compare_readings.py'
    local=rel/'outputs.json'
    meta=target/consensus.parent/'replication/verified.json'
    proof=json.loads(meta.read_text())
    pins=json.loads((target/local).read_text())
    if (pins[str(file)] != 'ad9f0c0cd43ffe9ebf8ce0bdb2cc543eb9729156b509866827c17ba8d48a2202'
        or digest(ROOT/'research'/file) != '268e61fed496a9c6cd19222f8488b84174a7c25cae70e652ee51aeda68d1558e'
        or proof['files'][str(local)] != digest(target/local)):
        raise ValueError('Unexpected reader source or private receipt')
    pins[str(file)]=digest(ROOT/'research'/file)
    (target/local).write_text(json.dumps(pins,indent=2)+'\n')
    proof['files'][str(local)]=digest(target/local)
    meta.write_text(json.dumps(proof,indent=2)+'\n')
    shutil.copytree(ROOT/'research', target, dirs_exist_ok=True)
    # A local HTML footer no longer carries personal attribution. Compare the underlying
    # study byte for byte after substituting that footer, then verify its new hash.
    template = target/'post_presentation/programme/desk.html'
    final = target/'Filing Risk Review.html'
    receipt = template.parent/'validation/checks.json'
    recorded = json.loads(receipt.read_text())
    if recorded['html_sha256'] != digest(final):
        raise ValueError('The locally supplied study does not match its receipt.')
    import re
    pattern = r'<footer class="wrap">[^<]*</footer>'
    new_footer = re.search(pattern, template.read_text()).group()
    normalized, count = re.subn(pattern, new_footer, final.read_text())
    if count != 1:
        raise ValueError('Unexpected footer count')
    final.write_text(normalized)
    recorded['html_sha256'] = digest(final)
    receipt.write_text(json.dumps(recorded, indent=2)+'\n')


def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path,help='Root of your own offline research snapshot')
    parser.add_argument('--full',action='store_true',help='Re-estimate the historical models before checking the outputs')
    parser.add_argument('--paper-only',action='store_true')
    args=parser.parse_args()
    source=args.directory.resolve()
    if not __debug__ or not (source/'post_presentation/programme/validation/checks.json').is_file():
        parser.error('Use standard Python with the dated private input tree. For an open example run scripts/study.py demo.')
    with TemporaryDirectory() as tmp:
        work=Path(tmp)/'study'
        stage(source, work)
        env={**os.environ,'MPLCONFIGDIR':str(Path(tmp)/'figures'),'PYTHONNOUSERSITE':'1'}
        env.pop('PYTHONPATH',None)
        env.pop('PYTHONOPTIMIZE',None)
        def job(cwd, *args):
            subprocess.run([sys.executable,'-B',*args],cwd=cwd,check=True,env=env)
        if not args.paper_only:
            job(work,'batch/run_programme.py','--check',*(['--full'] if args.full else []))
        for name in CHECKS:
            print('Checking',name,flush=True)
            job(work/'Paper','analysis/'+name+'.py',*(['--project',str(work)] if name in {'policy_audit','remaining_checks'} else []))
    print('PASS. Verified the supplied snapshot and',len(CHECKS),'paper calculations. No new model votes were collected.')


if __name__=='__main__':
    run()
