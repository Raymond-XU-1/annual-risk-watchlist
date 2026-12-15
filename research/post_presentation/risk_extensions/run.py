"""Rebuild locked extension results. Use a new destination to preserve the study snapshot."""
from pathlib import Path
import sys
if not __debug__:raise RuntimeError('Checks require Python without -O.')
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'src'))
import cases2b,targets2b,evaluation2b,placebo2b,recheck2b
from sections import sha

def main():
    out=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root/'replay'
    project=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else root.parents[1]
    if out in (root,root/'output',root/'inputs',root/'src',project):raise ValueError('Use a new output folder.')
    out.mkdir(exist_ok=False,parents=True)
    import blind2b
    blind2b.blank(out)
    c,g=cases2b.load(project,out)
    scored,pending,names=targets2b.execute(c,g,out)
    scores,tests=evaluation2b.compare(c,scored,names,out)
    placebo2b.diagnostics(c,g,scored,out)
    check=recheck2b.verify(project,c,g,out,names)
    if len(sys.argv)>3:
        assert recheck2b.verify_sources(Path(sys.argv[3]))==54
    (out/'pending.sha256').write_text(sha((out/'pending.csv').read_bytes())+'  pending.csv\n')
    import view2b
    view2b.build(out)
    print(check['status'],len(c),'pairs,',len(scored),'case-target-origin rows,',len(scores),'score rows,',len(pending),'pending rows')
if __name__=='__main__':main()
