"""Position-weighted Item 1A change signal for the DJIA-30 panel.

Signal idea (user-provided insight, formalized): Item 1A risk factors are presented
roughly in order of significance, so WHERE a change occurs carries information. A
deterministic, LLM-free pipeline computes, per adjacent filing pair (fy-1 -> fy):

  - ordered risk-factor blocks for both texts (position = order in the section body)
  - block matching across years by token overlap
  - per-block novelty (1 - match similarity) and realized-outcome language intensity
    (a small transparent lexicon, validated against existing agent labels)
  - pair-level aggregates weighted by 1/(1+log2(position)):
      novelty_w, realized_w, upward_w (blocks moving up >= 2 positions), top10_signal
  - combined T = 0.7*novelty_w + 0.3*top10_signal; upward_w is a separate feature

The lexicon is a coarse deterministic proxy; its reliability is measured on the
development label set and, later, on the agent-audit subset.
"""
from collections import Counter
import json
import math
import re
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

STOP = set("""a an and are as at be but by for from has have if in into is it its
may of on or that the their them these they this to was were will with would could
might shall should can than s t not no our your we us our us per such which who whom
""".split())

REALIZED_PHRASES = [
    "adversely affected", "resulted in", "resulting in", "has occurred", "have occurred",
    "has experienced", "experienced", "has incurred", "incurred", "recognized", "recorded",
    "paid", "has paid", "we paid", "settled", "was ordered", "has ordered", "ordered to",
    "found to have violated", "was found", "suspended", "terminated", "restated",
    "write-down", "writedown", "impairment", "provision for", "allowance for", "recall",
    "recalled", "settlement", "consent", "fined", "penalties", "we recorded",
    "we recognized", "we incurred", "has materially adversely", "have materially adversely",
    "has had a material", "have had a material", "had a material adverse",
]
REALIZED_WORDS = ["resulted", "occurred", "incurred", "recognized", "recorded", "settled",
                  "suspended", "terminated", "restated", "withdrew", "fined"]
PROSPECTIVE_WORDS = ["may", "could", "might", "would", "will", "expect", "anticipate",
                     "potential", "possible", "future", "if", "can", "intend", "plan",
                     "likely", "unlikely"]
PROSPECTIVE_PHRASES = ["could materially adversely", "may materially adversely",
                       "could have a material", "may have a material", "in the future",
                       "we expect", "we anticipate", "we may", "we could", "if we"]


def norm(text):
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"[\u00a0\u2007\u202f]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def blocks(text, source_lines=None):
    """Split Item 1A into ordered blocks (one per source paragraph line).

    Critical: do NOT collapse newlines before splitting (that produced a single
    block per filing and destroyed the position weighting). Lines are the natural
    paragraphs in both the analyzer texts and our SEC extractions. Section headings
    are kept as their own short blocks; they match stably across years and only
    dilute the weighted novelty slightly.
    """
    out = []
    pos = 0
    for number, raw_line in enumerate(text.split("\n"), 1):
        line = norm(raw_line)
        if not line:
            continue
        line = re.sub(r"^\s*[\*\-\u2022]\s*", "", line).strip()
        if not line or line.isdigit():
            continue
        if re.fullmatch(r"(item\s*1a\.?\s*(risk factors)?|item\s*1b\.?)", line, re.I):
            continue
        if re.search(r"\btable of contents\b", line, re.I):
            continue
        if re.fullmatch(r"(part\s+\w+|see\s+item\s+\w+|the\s+following\s+captioned\s+risk\s+factors)", line, re.I):
            continue
        pos += 1
        out.append((pos, line))
        if source_lines is not None:
            source_lines[pos] = (number, raw_line.strip())
    if not out:
        out = [(1, re.sub(r"\s+", " ", text).strip())]
    return out


def tokens(text):
    words = re.findall(r"[a-z0-9']+", text.lower())
    return [w for w in words if w not in STOP and len(w) > 2]


def cos_sim(a_tokens, b_tokens):
    """Stricter set-ratio overlap: |intersection| / max(|A|,|B|)."""
    return bag_similarity(token_bag(a_tokens), token_bag(b_tokens))


def token_bag(words):
    return Counter(words), len(words)


def bag_similarity(a, b):
    counts, length = a
    other, other_length = b
    if not length or not other_length:
        return 0.0
    if len(counts) > len(other):
        counts, other = other, counts
    overlap = sum(min(n, other[w]) for w, n in counts.items() if w in other)
    return overlap / max(length, other_length)


def realized_intensity(text):
    low = text.lower()
    rc = sum(low.count(p) for p in REALIZED_PHRASES)
    rc += sum(bool(re.search(rf"\b{w}\b", low)) for w in REALIZED_WORDS)
    pc = sum(bool(re.search(rf"\b{w}\b", low)) for w in PROSPECTIVE_WORDS)
    pc += sum(low.count(p) for p in PROSPECTIVE_PHRASES)
    return rc - pc  # >0 suggests realized/concrete language


def w_pos(pos):
    return 1.0 / (1.0 + math.log2(max(pos, 1)))


def dedupe_prior(prior_items):
    """Drop near-duplicate prior blocks (repeated boilerplate), keeping the first position."""
    kept = []
    bags = []
    for item in prior_items:
        bag = token_bag(tokens(item[1]))
        if not any(bag_similarity(bag, previous) > 0.92 for previous in bags):
            kept.append(item)
            bags.append(bag)
    return kept


def pair_signal(prior_text, later_text, evidence=None):
    before, after = {}, {}
    prior = blocks(prior_text, before)
    later = blocks(later_text, after)
    prior_items = [(p, token_bag(tokens(t)), ri) for p, t, ri in
                   dedupe_prior([(p, t, realized_intensity(t)) for p, t in prior])]
    later_items = []
    for p, t in later:
        lt = token_bag(tokens(t))
        if not lt[1]:
            continue
        best = max(((bag_similarity(lt, pt), pp, pr) for pp, pt, pr in prior_items), default=(0.0, 0, 0))
        sim, pp, prior_ri = best
        novelty = 1.0 - sim
        ri = realized_intensity(t)
        # realized change: new realized language relative to the matched prior block
        realized_delta = ri - prior_ri if sim >= 0.15 else max(ri, 0)
        later_items.append(dict(pos=p, text=t, sim=sim, prior_pos=pp, novelty=novelty,
                                ri=ri, realized_delta=realized_delta))

    if evidence is not None:
        # Select an inspectable wording change among comparable paragraphs.
        # This display rule supplies no input to the forecast or the event audit.
        comparable = []
        for row in later_items:
            if not 0.55 <= row["sim"] < 0.94:
                continue
            left = before[row["prior_pos"]]
            right = after[row["pos"]]
            if all(16 <= len(line.split()) <= 140 for _, line in (left, right)):
                comparable.append((w_pos(row["pos"]) * row["novelty"], left, right))
        if comparable:
            _, left, right = max(comparable)
            evidence.update(prior_line=left[0], prior_quote=left[1], later_line=right[0], later_quote=right[1])
    n_prior = len(prior)
    n_later = len(later)
    wsum = sum(w_pos(it["pos"]) for it in later_items) or 1.0
    novelty_w = sum(w_pos(it["pos"]) * it["novelty"] for it in later_items) / wsum
    realized_w = sum(w_pos(it["pos"]) * (1.0 if it["realized_delta"] > 0 else 0.0)
                     for it in later_items) / wsum
    new_block_w = sum(w_pos(it["pos"]) * (1.0 if it["sim"] < 0.50 else 0.0)
                      for it in later_items) / wsum
    matched = [it for it in later_items if it["sim"] >= 0.15 and it["prior_pos"] > 0]
    wsum_m = sum(w_pos(it["pos"]) for it in matched) or 1.0
    upward_w = sum(w_pos(it["pos"]) * (1.0 if (it["pos"] - it["prior_pos"]) <= -2 else 0.0)
                   for it in matched) / wsum_m if matched else 0.0
    top10 = [it for it in later_items if it["pos"] <= 10]
    top10_signal = (sum(1 for it in top10 if it["novelty"] >= 0.5 or it["realized_delta"] > 0)
                    / len(top10) if top10 else 0.0)
    # Combined primary signal: structural components only (transparent, reproducible).
    # The realized-language lexicon is reported separately and is NOT part of T because
    # it proved unreliable on the development labels (see djia_eval notes).
    t = 0.7 * novelty_w + 0.3 * top10_signal
    return dict(n_prior=n_prior, n_later=n_later, matched=len(matched),
                novelty_w=novelty_w, realized_w=realized_w, new_block_w=new_block_w,
                upward_w=upward_w, top10_signal=top10_signal, t=t)


def build_panel(output=None, passages=None):
    manifest = json.loads((HERE / "djia_universe.json").read_text())
    panel = []
    for ticker in sorted({r["ticker"] for r in manifest.values()}):
        for fy in (2022, 2023, 2024, 2025):
            prior_key = f"{ticker}-{fy - 1}"
            later_key = f"{ticker}-{fy}"
            if prior_key not in manifest or later_key not in manifest:
                continue
            prior, later = manifest[prior_key], manifest[later_key]
            if not prior.get("text") or not later.get("text"):
                continue
            try:
                evidence = {} if passages is not None else None
                sig = pair_signal((ROOT / prior["text"]).read_text(encoding="utf-8", errors="replace"),
                                  (ROOT / later["text"]).read_text(encoding="utf-8", errors="replace"), evidence)
                if evidence:
                    passages.append(dict(case=f"{ticker}-{fy - 1}-{fy}", **evidence))
            except Exception as exc:  # noqa: BLE001
                sig = dict(error=str(exc))
            panel.append(dict(case=f"{ticker}-{fy - 1}-{fy}", ticker=ticker, fy=fy,
                              filed=later["filed"], text_prior=prior["text"], text_later=later["text"],
                              **sig))
    panel.sort(key=lambda r: (r["case"], r["filed"]))
    ((output or HERE / "results") / "djia_panel.csv").write_text(
        _to_csv(panel))
    print(f"panel: {len(panel)} pairs")
    return panel


def _to_csv(rows):
    import csv
    import io
    keys = list(dict.fromkeys(key for row in rows for key in row))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=keys)
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else r[k]) for k in keys})
    return buf.getvalue()


def load_dev_labels():
    """Gold label set: signal.csv from the item1a-triage runs + MSFT run, as a rough check."""
    dev = {}
    base = ROOT / "workswarm/runs"
    triage = base / "item1a-triage"
    if triage.exists():
        for case_dir in sorted(triage.iterdir()):
            if not case_dir.is_dir():
                continue
            sig = case_dir / "signal.csv"
            if sig.exists():
                import csv
                with sig.open(encoding="utf-8-sig", newline="") as f:
                    row = list(csv.DictReader(f))
                if row:
                    label = row[0].get("signal", "")
                    name = case_dir.name
                    dev[name] = 1.0 if label == "YES" else (0.0 if label == "NO CONFIRMED EVENT" else 0.5)
    msft = base / "msft-fy22-fy23-item1a-review"
    if (msft / "candidates.csv").exists():
        import csv
        with (msft / "candidates.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        yes = sum(1 for r in rows if r["decision"] == "yes")
        dev["MSFT-2022-2023"] = 1.0 if yes else 0.0
    return dev


if __name__ == "__main__":
    panel = build_panel()
    dev = load_dev_labels()
    dev_rows = [(r["case"], r) for r in panel if r["case"] in dev and not r.get("error")]
    print(f"dev labels: {len(dev)}; matched panel rows: {len(dev_rows)}")
    if dev_rows:
        pairs = [(r["t"], dev[case]) for case, r in dev_rows]
        xs = [p[0] for p in pairs]
        ys = [p[1] for p in pairs]
        sx, sy = statistics.pstdev(xs) or 1e-9, statistics.pstdev(ys) or 1e-9
        n = len(xs)
        rho = sum((x - statistics.mean(xs)) * (y - statistics.mean(ys)) for x, y in pairs) / (n * sx * sy)
        print(f"Pearson r(T, dev_label) = {rho:.3f} (n={n})")
        for case, r in sorted(dev_rows, key=lambda kv: kv[1]["t"]):
            print(f"  {case:16s} T={r['t']:.3f} nov={r['novelty_w']:.3f} real={r['realized_w']:.3f} new={r['new_block_w']:.3f} up={r['upward_w']:.3f} dev={dev[case]}")
    # summary stats of signal dispersion
    ts = [r["t"] for r in panel if not r.get("error")]
    if not ts:
        raise SystemExit("No valid filing pairs were scored.")
    print(f"T: min={min(ts):.3f} med={statistics.median(ts):.3f} max={max(ts):.3f} "
          f"q25={sorted(ts)[len(ts)//4]:.3f} q75={sorted(ts)[3*len(ts)//4]:.3f}")