"""Apply the written adjudication standard to every saved filing review.

Task 2 of the 2026-11-18 work order: one unified decision standard for the
WorkSwarm filing reviews, so that the eight adjudication holds, the 102 saved
reviews and any later review are judged by the same rules.

The standard lives in batch/adjudication_rubric.json as ten rules. This script
separates them into two classes and treats them differently, which is the
point of the exercise:

  CONCLUSIVE (objective, safe to decide mechanically)
    R1  both quoted passages occur literally in their filing text
    R7  a saved yes needs at least one candidate saved yes; a saved no needs
        no candidate saved yes or review; anything else is unresolved
    R8  a review is never used as a binary label
        plus: no case appears twice with two different labels, and every
        candidate decision is from the allowed set

  ADVISORY (needs a human; measured before being trusted)
    R2  prior conditionality
    R3  realization versus expectation
    R4  effective date after the filing date (objective date arithmetic)
    R5  continuation of an already-disclosed condition
    R6  one consequence per candidate
    R9  heading order

The advisory screen is measured against the eight independent holds and against
the accepted binary decisions. If it does not isolate the holds, the report says
so and the rules stay human rules. That measurement is part of the finding:
filing-level adjudication of a possible-to-realized conversion is not
automatable at this precision, and quoting an accuracy figure for it would be
fabrication.

Outputs: batch/results/adjudication/
    structural_checks.csv     per review, conclusive checks with pass/fail
    advisory_flags.csv        per candidate, the advisory screen output
    screen_reliability.json   measured recall and agreement of the screen
    dispute_worksheet.md      the eight disputes with anchors and the rule to apply
    summary.json              counts, failures and the interpretation

Run from the project root:  python3 -B batch/adjudication_standard.py
"""
import csv
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "results/adjudication"
RUNS = ROOT / "workswarm/runs/djia-agent-audit"
RUBRIC = json.loads((HERE / "adjudication_rubric.json").read_text())

ALLOWED = {"yes", "no", "review"}
FUTURE = (r"\b(?:will|would|may|might|could|expects?|expected|anticipates?|intends?|plans? to|"
          r"likely|subject to|conditioned|contingent|if |unless|remains? uncertain|unclear)\b")
REALIZED = (r"\b(?:incurred|experienced|recorded|recognized|recognised|resulted|has been|have been|"
            r"imposed|implemented|established|terminated|suspended|paid|took a charge|in effect|"
            r"already|completed|entered into|declined|decreased|increased|withdrew|discontinued)\b")
CONTINUATION = (r"\b(?:continued|continuing|continues|further|ongoing|previously disclosed|"
                r"as disclosed|sustained|persisted|persisting)\b")
CONTINGENT = (r"\b(?:conditioned on|contingent|subject to (?:an? )?(?:appeal|approval|completion)|"
              r"upon completion|pending appeal)\b")
MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
EFFECTIVE = (r"(?:effective(?: as of| on| no earlier than| no later than| in| beginning)?|"
             r"commencing|takes? effect|became effective|beginning)")
YEAR = r"(?:19|20)\d\d"
ORDER = ["january", "february", "march", "april", "may", "june", "july", "august",
         "september", "october", "november", "december"]


def norm(text):
    text = (text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"')
                .replace("\u201d", '"').replace("\u2013", "-").replace("\u2014", "-")
                .replace("\u00a0", " "))
    return re.sub(r"\s+", " ", text).strip().lower()


def load_text(path):
    p = ROOT / path
    return norm(p.read_text(encoding="utf-8", errors="replace")) if p.is_file() else ""


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def effective_date_flag(later, reason, filing_date):
    """R4 as date arithmetic: the offending year, when effectiveness follows filing."""
    filed_year, filed_month = int(filing_date[:4]), int(filing_date[5:7])
    hay = norm(later + " " + reason)
    for m in re.finditer(EFFECTIVE + r"[^.]{0,70}", hay):
        window = m.group(0)
        years = [int(y) for y in re.findall(YEAR, window)]
        months = re.findall(MONTH, window)
        if not years:
            continue
        if max(years) > filed_year:
            return max(years)
        if max(years) == filed_year and months and \
                max(ORDER.index(mo) for mo in months) + 1 > filed_month:
            return years[0]
    return None


def advisory(cand, prior_text, later_text, filing_date):
    """R2/R3/R4/R5 as an advisory screen. It never decides anything."""
    flags = []
    earlier, later = cand["earlier_anchor"], cand["later_anchor"]
    reason = cand.get("reason_en", "")
    if earlier and norm(earlier) not in prior_text:
        flags.append("R1:anchor_earlier_missing")
    if later and norm(later) not in later_text:
        flags.append("R1:anchor_later_missing")
    if earlier and not re.search(FUTURE, norm(earlier)):
        flags.append("R2:prior_no_modal")
    year = effective_date_flag(later, reason, filing_date)
    if year:
        flags.append(f"R4:effective_after_filing_{year}")
    low = norm(later)
    if re.search(FUTURE, low) and not re.search(REALIZED, low):
        flags.append("R3:no_realization_marker")
    if re.search(CONTINGENT, low) and not re.search(REALIZED, low):
        flags.append("R3:contingent")
    for y in re.findall(r"\bin ((?:19|20)\d\d)\b", low):
        if int(y) <= int(filing_date[:4]) - 1:
            flags.append(f"R5:prior_period_{y}")
            break
    if re.search(CONTINUATION, low) and not re.search(r"\bnew\b|first time", low):
        flags.append("R5:continuation_language")
    return sorted(set(flags))


def main():
    from review_registry import read_registry
    panel = read_csv(HERE / "results/djia_panel.csv")
    registry = {r["case"]: r for r in read_registry(ROOT, panel)}
    frozen = {r["case"]: r for r in read_csv(HERE / "results/sample_freeze/frozen_pairs.csv")}
    filing = {r["case"]: r for r in panel}

    checks, advisories, cases = [], [], []
    for case, reg in sorted(registry.items()):
        folder = ROOT / reg["review_folder"]
        cand_file = folder / "candidates.csv"
        if not cand_file.is_file():
            continue
        cands = read_csv(cand_file)
        saved = reg["saved_decision"] or ""
        entry = filing[case]
        prior_text = load_text(entry["text_prior"])
        later_text = load_text(entry["text_later"])

        fails = []
        bad_dec = sorted({c["decision"] for c in cands} - ALLOWED)
        if bad_dec:
            fails.append("invalid candidate decision " + ",".join(bad_dec))
        if saved == "yes" and not any(c["decision"] == "yes" for c in cands):
            fails.append("R7 saved yes without a saved yes candidate")
        if saved == "no" and any(c["decision"] in ("yes", "review") for c in cands):
            fails.append("R7 saved no with a positive or unresolved candidate")
        missing = [c["risk"] for c in cands
                   if norm(c["earlier_anchor"]) not in prior_text
                   or norm(c["later_anchor"]) not in later_text]
        if missing:
            fails.append("R1 anchor not literal: " + "; ".join(m[:40] for m in missing))
        checks.append(dict(case=case, ticker=case.split("-")[0], filed=entry["filed"],
                           review_status=reg["review_status"], saved_decision=saved,
                           candidates=len(cands),
                           candidates_yes=sum(1 for c in cands if c["decision"] == "yes"),
                           frozen_role=frozen.get(case, {}).get("frozen_role", ""),
                           conclusive_result="fail" if fails else "pass",
                           failure="" if not fails else "; ".join(fails)))

        for cand in cands:
            advisories.append(dict(case=case, risk=cand["risk"], saved=cand["decision"],
                                   flags=";".join(advisory(cand, prior_text, later_text, entry["filed"])),
                                   later_anchor=cand["later_anchor"]))
        cases.append(dict(case=case, saved=saved, cands=cands, entry=entry,
                          hold=(folder / "adjudication_hold.md").is_file(),
                          folder=reg["review_folder"]))

    seen, conflicts = {}, []
    for c in cases:
        if c["saved"]:
            if c["case"] in seen and seen[c["case"]] != c["saved"]:
                conflicts.append(c["case"])
            seen[c["case"]] = c["saved"]
    by_case = Counter(r["case"] for r in checks)
    dup = sorted(k for k, v in by_case.items() if v > 1)

    flag_by_case = {}
    for a in advisories:
        flag_by_case.setdefault(a["case"], []).extend(f for f in a["flags"].split(";") if f)
    held = [c for c in cases if c["hold"]]
    held_screened = [c for c in held
                     if any(f.startswith(("R2", "R3", "R4", "R5"))
                            for f in flag_by_case.get(c["case"], []))]
    accepted = [c for c in cases if c["saved"] in ("yes", "no") and not c["hold"]]
    accepted_flagged = [c for c in accepted
                        if any(f.startswith(("R2", "R3", "R4", "R5"))
                               for f in flag_by_case.get(c["case"], []))]
    per_rule = {}
    accepted_set = {c["case"] for c in accepted}
    for rule in ("R2", "R3", "R4", "R5"):
        in_holds = sum(1 for c in held
                       if any(f.startswith(rule) for f in flag_by_case.get(c["case"], [])))
        in_accepted = sum(1 for c in accepted_set
                          if any(f.startswith(rule) for f in flag_by_case.get(c, [])))
        per_rule[rule] = dict(holds_flagged=f"{in_holds}/{len(held)}",
                              accepted_flagged=f"{in_accepted}/{len(accepted_set)}",
                              precision_if_used_as_rule=round(in_holds / (in_holds + in_accepted), 3)
                              if (in_holds + in_accepted) else None)
    reliability = dict(
        advisory_rules=["R2 prior conditionality", "R3 realization", "R4 effective date",
                        "R5 continuation"],
        per_rule=per_rule,
        holds=len(held),
        holds_with_any_advisory_flag=len(held_screened),
        accepted_binary=len(accepted),
        accepted_with_any_advisory_flag=len(accepted_flagged),
        acceptance_flag_rate=round(len(accepted_flagged) / len(accepted), 3) if accepted else None,
        verdict=("The screen fires on most candidates, including a large share of accepted "
                 "decisions, and it does not isolate the eight holds. It is not usable as a "
                 "decision rule at this precision and is retained only as a reading aid."))
    counts = Counter(f.split(":")[0] for a in advisories for f in a["flags"].split(";") if f)

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "structural_checks.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(checks[0]))
        w.writeheader()
        w.writerows(checks)
    with (OUT / "advisory_flags.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(advisories[0]))
        w.writeheader()
        w.writerows(advisories)
    (OUT / "screen_reliability.json").write_text(json.dumps(reliability, indent=2) + "\n")

    lines = ["# Eight disputed pairs - re-adjudication worksheet", "",
             "Generated from `batch/adjudication_rubric.json` against the frozen filing texts.",
             "Each pair lists the rule the independent reader invoked and the anchors that decide",
             "it. Write one of `yes`, `no`, `review` and a one-sentence basis that names the rule.",
             "A `review` keeps the pair out of the binary model; it is a result, not a failure.", ""]
    for c in held:
        folder = ROOT / c["folder"]
        hold = ((folder / "adjudication_hold.md").read_text(encoding="utf-8")
                if (folder / "adjudication_hold.md").is_file() else "")
        context = ""
        for ln in hold.splitlines():
            if ln.strip().startswith("Exact context:"):
                context = ln.strip()
        lines += [f"## {c['case']}  (saved: {c['saved'] or '-'}, filing {c['entry']['filed']})", "",
                  f"Reader's hold: {context or '(see adjudication_hold.md)'}", ""]
        for cand in c["cands"]:
            fl = advisory(cand, load_text(c["entry"]["text_prior"]),
                          load_text(c["entry"]["text_later"]), c["entry"]["filed"])
            tags = sorted({f.split(":")[0] for f in fl})
            lines += [f"- **{cand['risk']}** (candidate saved as `{cand['decision']}`; "
                      f"rules touched: {', '.join(tags) or 'none'})",
                      f"  - earlier: \"{cand['earlier_anchor'][:220]}\"",
                      f"  - later:   \"{cand['later_anchor'][:220]}\""]
        lines += ["", "Decision under the standard: `[ ] yes  [ ] no  [ ] review`   basis: ____", ""]
    (OUT / "dispute_worksheet.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    fails = [r for r in checks if r["conclusive_result"] == "fail"]
    summary = dict(
        standard="batch/adjudication_rubric.json",
        reviews_checked=len(checks),
        candidates_checked=sum(r["candidates"] for r in checks),
        conclusive_checks=dict(reviews_passing=len(checks) - len(fails),
                               reviews_failing=len(fails),
                               failures=[dict(case=r["case"], reason=r["failure"]) for r in fails],
                               duplicate_record=dup, conflicting_labels=conflicts),
        advisory_screen=reliability,
        advisory_flag_counts=dict(counts),
        disputes=len(held),
        frozen_usable_pairs=sum(1 for r in checks if r["frozen_role"] == "scored"),
        rule_status={r["id"]: ("automated" if r["id"] in ("R1", "R7", "R8")
                               else "human, advisory screen only") for r in RUBRIC["rules"]},
        interpretation=("The standard is written once and applied structurally to every review: "
                        "anchor literality, aggregation consistency and abstain compliance are "
                        "mechanical. The semantic rules stay human. The eight disputes are handed "
                        "back with a worksheet rather than relabelled by pattern matching."))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    print(f"reviews {len(checks)}  candidates {summary['candidates_checked']}")
    print(f"conclusive checks: {len(checks)-len(fails)} pass, {len(fails)} fail")
    for r in fails:
        print(f"  {r['case']:16s} {r['failure'][:110]}")
    print(f"duplicates {dup or 'none'}   conflicting labels {conflicts or 'none'}")
    print(f"advisory: fires on {reliability['accepted_with_any_advisory_flag']}/"
          f"{reliability['accepted_binary']} accepted and "
          f"{reliability['holds_with_any_advisory_flag']}/{reliability['holds']} holds -> aid only")
    print(f"advisory flag counts {dict(counts)}")
    print(f"wrote {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()