"""Rank current-year sentences and retrieve a comparable prior-year sentence."""
import math
import re
from collections import Counter, defaultdict

STOP = set("about after also and any are as at be been by can company could did do for from had has have if in including into is it may of on or our than that the their these this those to was we which will with would".split())
PAST = re.compile(r"\b(incurred|recorded|recognized|terminated|suspended|disrupted|delayed|reduced|impaired|adversely (?:affected|impacted)|resulted in|were unable|has experienced|have experienced)\b", re.I)
POSSIBLE = re.compile(r"\b(could|may|might|potential|possible|risk of)\b", re.I)


def sentences(section):
    # Keep exact substrings for subsequent checking. Ignore paragraph numbering.
    unique = {}
    for block in re.split(r"\[P\d+\]|\n+", section):
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z“"])', block):
            sentence = sentence.strip()
            if len(sentence.split()) >= 8:
                unique[sentence] = None
    return list(unique)


def tokens(sentence):
    return set(re.findall(r"[a-z]{3,}", sentence.lower())) - STOP


def rank(earlier, later):
    prior = sentences(earlier)
    current = sentences(later)
    if not prior or not current:
        raise ValueError("Both filings need readable sentences")
    old_words = [tokens(s) for s in prior]
    new_words = [tokens(s) for s in current]
    df = Counter(w for words in old_words + new_words for w in words)
    weights = {w: 1 + math.log((1+len(prior)+len(current))/(1+n)) for w,n in df.items()}
    postings = defaultdict(list)
    for i, words in enumerate(old_words):
        for w in sorted(words):
            postings[w].append(i)
    sizes = [sum(weights[w] for w in sorted(words)) for words in old_words]
    output = []
    for order, (sentence, words) in enumerate(zip(current,new_words)):
        overlap = defaultdict(float)
        for word in sorted(words):
            for i in postings[word]:
                overlap[i] += weights[word]
        if not overlap:
            continue
        mass = sum(weights[w] for w in sorted(words))
        def similarity(i):
            return overlap[i] / (sizes[i] + mass - overlap[i])
        index = max(overlap, key=lambda i: (similarity(i), -i))
        sim = similarity(index)
        novel = 1 - sim
        realized = bool(PAST.search(sentence))
        prior_possible = bool(POSSIBLE.search(prior[index]))
        # Reward observed language and an identifiable topic match. Scores order
        # a reading queue only; a sentence can mix prospective and past clauses.
        score = (2*realized + prior_possible * 0.5 + novel) * min(1,sim/0.12)
        output.append(dict(later_sentence=sentence, prior_suggestion=prior[index],
                           similarity=round(sim,6), novelty=round(novel,6),
                           priority=round(score,6), source_order=order))
    return output


def ranked(rows, metric):
    return sorted(rows, key=lambda r: (-r[metric], r["source_order"]))
