"""Risk-heading extraction and order comparison for a filing pair (read-only).

A heading is a text line whose whole caption is emphasised (bold/italic or a
heading tag) in the corresponding primary document, appears exactly once in the
extracted text, and has at least four words. Order is compared only for exact
shared captions (normalised case and punctuation), which is the rubric's R9
requirement.

Usage:
  python3 -B batch/hold_closure_20261119/tools/heading_order.py PRIOR_TEXT PRIOR_RAW LATER_TEXT LATER_RAW
"""
import re
import sys
from collections import Counter
from pathlib import Path

from inspect_raw import item1a_lines, load

EMPHASIS = re.compile(r"font-weight\s*:\s*(bold|[6-9]00)|font-style\s*:\s*italic", re.I)
WORDS = re.compile(r"[a-z0-9]+")
BLOCK = {"p", "div", "td", "th", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}
EMPH = {"b", "strong", "em", "i", "h1", "h2", "h3", "h4", "h5", "h6"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
        "source", "track", "wbr"}
NOISE = re.compile(r"\b(form 10 k|annual report|table of contents|forward looking statements?)\b")


def key(text):
    return " ".join(WORDS.findall(text.lower()))


class Styled:
    def __init__(self):
        self.stack = []
        self.parts = []
        self.found = set()

    def flush(self):
        if self.parts:
            self.found.add(key("".join(self.parts)))
            self.parts = []

    def feed(self, tree):
        for el in tree.iter():
            tag = el.tag if isinstance(el.tag, str) else ""
            if tag in VOID:
                if tag == "br":
                    self.parts.append(" ")
            if tag in BLOCK:
                self.flush()
            style = (el.get("style") or "") if hasattr(el, "get") else ""
            emph = tag in EMPH or bool(EMPHASIS.search(style))
            if emph:
                inherited = any(t[1] for t in self.stack)
                self.stack.append((tag, True or inherited))
                if el.text:
                    self.parts.append(el.text)
                for child in el:
                    if isinstance(child.tag, str) and child.tag in EMPH:
                        continue
                    if child.text:
                        self.parts.append(child.text)
                    if child.tail:
                        self.parts.append(child.tail)
                if el.tail:
                    self.parts.append(" ")
                self.flush()
            else:
                for child in el:
                    if isinstance(child.tag, str):
                        pass


def styled_headings(tree):
    """Every element that is emphasis-styled, keyed on its own text content."""
    out = set()
    emph = re.compile(r"font-weight\s*:\s*(bold|[6-9]00)|font-style\s*:\s*italic", re.I)
    for el in tree.iter():
        tag = el.tag if isinstance(el.tag, str) else ""
        style = (el.get("style") or "") if hasattr(el, "get") else ""
        if not (tag in EMPH or emph.search(style)):
            continue
        phrase = key(" ".join(el.itertext()))
        if phrase and len(phrase) < 400:
            out.add(phrase)
    return out


def headings(text_path, raw_path):
    lines = [l.strip() for l in Path(text_path).read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    tree, raw, enc = load(raw_path)
    styled = styled_headings(tree)
    counts = Counter(key(l) for l in lines)
    heads = {}
    for i, line in enumerate(lines, 1):
        k = key(line)
        if not k or k not in styled or counts[k] != 1:
            continue
        if len(k.split()) < 4 or NOISE.search(k):
            continue
        heads[k] = (i, line)
    return heads, lines, styled


def main(prior_text, prior_raw, later_text, later_raw):
    a, la, sa = headings(prior_text, prior_raw)
    b, lb, sb = headings(later_text, later_raw)
    shared = [k for k in a if k in b]
    print("prior headings", len(a), "later headings", len(b), "exact shared", len(shared))
    pairs = []
    for k in shared:
        ia, ca = a[k]
        ib, cb = b[k]
        pairs.append((ia, ib, ca, cb))
    pairs.sort()
    print("\nSHARED CAPTIONS (prior line -> later line)")
    for ia, ib, ca, cb in pairs:
        print(f"  {ia:5d} -> {ib:5d}  {ca[:110]}")
    rev = []
    for i in range(len(pairs)):
        for j in range(i + 1, len(pairs)):
            if pairs[i][1] > pairs[j][1]:
                rev.append((pairs[i][2], pairs[j][2], pairs[i][1], pairs[j][1]))
    print("\nREVERSALS", len(rev))
    for r in rev[:20]:
        print("   ", r[0][:70], "|", r[1][:70], r[2], r[3])
    if not shared:
        print("\ncity: no exact shared captions")
        print("prior sample headings:", [a[k][1][:60] for k in list(a)[:8]])
        print("later sample headings:", [b[k][1][:60] for k in list(b)[:8]])


if __name__ == "__main__":
    main(*sys.argv[1:5])