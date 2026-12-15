"""Rebuild the private source-derived inputs with no price access."""
from pathlib import Path
import sys,tempfile,contextlib,io
import archive,pairs,screens
src=Path(__file__).resolve().parents[1]/'inputs'
def run(project,zipfile):
    with tempfile.TemporaryDirectory() as d:
        target=Path(d)
        with contextlib.redirect_stdout(io.StringIO()):
            archive.main(zipfile,target)
        pairs.run(project,target,target,None)
        screens.run(project,target,target)
        for name in ('sources','matched_cache','eligibility','text','screens'):
            assert (target/(name+'.csv')).read_bytes()==(src/(name+'.csv')).read_bytes(),name
        print('Reproduced all five source and decision tables byte for byte.')
if __name__=='__main__':
    if sys.flags.optimize:raise SystemExit('Enable assertions.')
    project=Path(sys.argv[1]) if len(sys.argv)>1 else src.parents[2]
    run(project,project.parent/'sec_10k_reports.zip')

