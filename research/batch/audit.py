"""Calculate event precision and recall from a completed independent full-section audit."""
import argparse
import csv
import json
from pathlib import Path

from run import PAIRS, read_csv, run_folder, source, verify


def score(case, reference_file, matched_file):
    verify(case)
    earlier,later = (source(r).read_text() for r in PAIRS[case])
    reference = read_csv(reference_file)
    events = set()
    for row in reference:
        event = row["event_id"].strip()
        if not event or event in events:
            raise ValueError("Each reference event needs a unique nonempty ID")
        for key,section in (("earlier_anchor",earlier),("later_anchor",later)):
            if not row[key].strip() or row[key] not in section:
                raise ValueError(f"Reference anchor absent for {event} in {key}")
        events.add(event)
    candidates = read_csv(run_folder(case)/"candidates.csv")
    flags = {i for i,r in enumerate(candidates,1) if r["decision"]=="yes"}
    used_flags, hit_events = set(), set()
    for row in read_csv(matched_file):
        flag,event = int(row["candidate_number"]),row["event_id"]
        if flag not in flags or flag in used_flags or event not in events or event in hit_events:
            raise ValueError("Every match must join a distinct agent positive and distinct reference event")
        used_flags.add(flag)
        hit_events.add(event)
    hits = len(hit_events)
    return dict(case=case,matched=hits,extra_flag=len(flags)-hits,missed=len(events)-hits,
                unresolved_candidates=sum(r["decision"]=="review" for r in candidates),
                precision=hits/len(flags) if flags else None,
                recall=hits/len(events) if events else None,
                missed_reference_ids=sorted(events-hit_events),extra_candidate_numbers=sorted(flags-used_flags))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case",choices=sorted(PAIRS))
    cli.add_argument("reference",type=Path)
    cli.add_argument("matches",type=Path)
    cli.add_argument("--full-sections-reviewed",action="store_true",required=True,
                     help="Confirm the independent reviewer completed both sections, including possible omissions")
    a=cli.parse_args()
    print(json.dumps(score(a.case,a.reference,a.matches),indent=2))
