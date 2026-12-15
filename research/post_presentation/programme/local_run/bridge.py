"""Verify the local study before exposing anything in the offline viewer."""
from evaluate import run, OUT, D, F, P, rows, write_json, Path, sys
from controls import main, DEST
def publish(file,full):
    result=run(full)
    main()
    result.update(contributions=rows(DEST/'contributions.csv'),sameCount=rows(DEST/'apply_same_count.csv'),
                  controls=rows(DEST/'simple_controls.csv'),forecasts=rows(OUT/'matched_cases.csv'))
    for r in result['readings']:
        t=r['ticker'];base=F/'blind_review/responses'/t
        r['notes']=(base/'review.md').relative_to(P).as_posix()
        r['quotes']=rows(base/'candidates.csv')
        r['file']=(base/'candidates.csv').relative_to(P).as_posix()
        assert len(r['quotes'])*2==r['anchors']
    write_json(file,result)
if __name__=='__main__':
    if not __debug__:raise SystemExit('Enable assertions')
    publish(Path(sys.argv[1]),'--full' in sys.argv)

