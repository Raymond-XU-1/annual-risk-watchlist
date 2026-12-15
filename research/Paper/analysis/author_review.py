"""Reproduce the aggregate author tally. No individual human labels are stored or inferred."""
from pathlib import Path
import argparse, json, sys
from collections import Counter

def require(valid, reason):
    if not valid:
        raise ValueError(reason)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project',type=Path,help='Optional full private project, for selection and vote checks only')
    args=p.parse_args()
    data=json.loads(Path(__file__).with_suffix('.json').read_text())
    yes=data['marks']['match_tick']
    diff=data['marks']['different_cross']
    n=data['reviewed_pairs']
    require(all(type(x) is int and x>=0 for x in (yes,diff,n)) and yes+diff==n==12, 'Check the tally and total')
    require((yes,diff)==(10,2), 'The manuscript and aggregate disagree')
    require(data['item_level_records_available'] is False and data['forecast_updated'] is False,'Review provenance changed')
    if args.project:
        root=args.project.resolve()/'post_presentation'/'programme'/'consensus'
        sys.path.insert(0,str(root))
        import private_review as review
        review.locks()
        votes,_=review.gather()
        selected=review.cases()
        eligible=sorted([r for r in votes if not r["unanimous"]],key=lambda r:review.sha(("human-review-"+r["case"]).encode()))
        require((len(votes),len(eligible))==(81,44),'Check sources and exclusions')
        require([r['case'] for r in eligible[:n]]==[x['key'] for x in selected],'Different packet')
        for row in eligible[:n]:
            split=Counter(row[a] for a in review.names)
            require(sorted(split.values())==[1,2],"No majority")
        samples=Counter(r['sample'] for r in eligible[:n])
        require(samples=={'External':9,'NewDates':2,'Repaired':1},'Check the selected groups')
        print('Verified 81 packets, 44 disagreements and 12 selected two-to-one splits. No labels exported.')
    print(f'Author agreement with the AI majority on disputed pairs = {yes}/{n} = {100*yes/n:.1f}%. Differences = {diff}.')
    print('The aggregate is author-reported. This check cannot reconstruct or independently confirm any individual mark.')
if __name__=='__main__':
    main()
