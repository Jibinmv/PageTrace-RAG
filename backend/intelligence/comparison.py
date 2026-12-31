"""Pairwise sentence alignment with explicit, conservative conflict rules."""

import re
from decimal import Decimal
from itertools import combinations

import numpy as np

from backend.intelligence.evidence import sections, shortlist, vectors
from backend.intelligence.extraction import DATE, NUMBER

NEGATION = re.compile(r"\b(?:not|never|no|cannot|prohibited|forbidden|excluded|banned)\b", re.I)
UNIT = re.compile(r"[\d.,+\s-]+")
UP = re.compile(r"\b(?:increas\w*|risen|rose|grew|higher|gained)\b", re.I)
DOWN = re.compile(r"\b(?:decreas\w*|declin\w*|fell|dropped|lower|lost)\b", re.I)


def measurements(text):
    values = []
    for number in NUMBER.findall(DATE.sub("", text)):
        amount = Decimal(re.search(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?", number)[0].replace(",", ""))
        unit = UNIT.sub("", number).replace("percent", "%")
        values.append((amount, unit))
    return values


def classify(left, right, cosine):
    a, b = left.casefold(), right.casefold()
    if a == b:
        return "similarities", "Identical statement"

    def skeleton(text):
        return set(re.findall("[a-z]+", NEGATION.sub("", NUMBER.sub("", DATE.sub("", text)))))

    x, y = skeleton(a), skeleton(b)
    same_subject = len(x & y) / max(1, len(x | y))
    dates = [DATE.findall(t) for t in (a, b)]
    numbers = [measurements(t) for t in (a, b)]

    # Similar wording alone does not establish agreement across named subjects.
    def names(text):
        return set(re.findall(r"\b[A-Z][a-zA-Z-]*\b", DATE.sub("", text))) - {"The", "An", "A"}

    first, second = names(left), names(right)
    if first - second and second - first:
        return "differences", "Different names or locations in related statements"
    if (UP.search(a) and DOWN.search(b)) or (DOWN.search(a) and UP.search(b)):
        if dates[0] == dates[1] and skeleton(UP.sub("", DOWN.sub("", a))) == skeleton(
            UP.sub("", DOWN.sub("", b))
        ):
            return "conflicts", "Opposite directions of change"
        return "differences", "Different directions or periods"
    if same_subject >= 0.82 and len(x & y) >= 2:
        if dates[0] != dates[1] and any(numbers):
            return "differences", "Different reporting dates or periods"
        if bool(NEGATION.search(a)) != bool(NEGATION.search(b)):
            return "conflicts", "Opposite polarity for a closely matched statement"
        if dates[0] and dates[1] and dates[0] != dates[1]:
            if not any(numbers) and re.search(
                r"\b(?:start\w*|end\w*|deadline|due|launch\w*|open\w*|date|complet\w*|expir\w*)\b",
                a,
            ):
                return "conflicts", "Different dates for a matching event"
            return "differences", "Different reporting dates or periods"
        if dates[0] == dates[1] and numbers[0] != numbers[1] and all(numbers):
            units = [[unit for _, unit in values] for values in numbers]
            if units[0] == units[1]:
                return "conflicts", "Different values for a matching statement and unit"
    if (
        dates[0] != dates[1]
        or numbers[0] != numbers[1]
        or bool(NEGATION.search(a)) != bool(NEGATION.search(b))
    ):
        return "differences", "Related topic with different qualifiers or values"
    if cosine >= 0.81 and same_subject >= 0.5:
        return "similarities", "Strong semantic and wording overlap"
    return "differences", "Related statements with different details"


def align(left, right, limit):
    a, va = left
    b, vb = right
    scores = va @ vb.T
    groups = {"similarities": [], "differences": [], "conflicts": []}
    used_a, used_b = set(), set()
    for flat in np.argsort(-scores, axis=None):
        i, j = map(int, divmod(int(flat), len(b)))
        similarity = float(scores[i, j])
        if similarity < 0.48:
            break
        if i in used_a or j in used_b:
            continue
        kind, reason = classify(a[i].text, b[j].text, similarity)
        used_a.add(i)
        used_b.add(j)
        if len(groups[kind]) < limit:
            groups[kind].append(
                {
                    "reason": reason,
                    "similarity": round(min(1.0, similarity), 4),
                    "sources": [a[i], b[j]],
                }
            )
    # A missing match is a coverage difference, not a contradictory assertion.
    for sources, used in ((a, used_a), (b, used_b)):
        for i, s in enumerate(sources):
            if len(groups["differences"]) >= limit:
                break
            if i not in used:
                groups["differences"].append(
                    {
                        "reason": "No aligned passage in the other selection",
                        "sources": [s],
                        "similarity": None,
                    }
                )
    return groups


def compare(store, ids, limit):
    docs = {}
    counts = {}
    for uid in ids:
        facts = [s for group in sections(store, uid) for s in group.facts]
        chosen = shortlist(facts, 128)
        counts[uid] = {"total": len(facts), "compared": len(chosen)}
        docs[uid] = (chosen, vectors(store, [s.text for s in chosen])) if chosen else ([], None)
    pairs = []
    for left, right in combinations(ids, 2):
        if not docs[left][0] or not docs[right][0]:
            pairs.append({"documents": [left, right], "status": "insufficient_evidence"})
        else:
            pairs.append(
                {
                    "documents": [left, right],
                    "status": "compared",
                    **align(docs[left], docs[right], limit),
                }
            )
    return {
        "coverage": counts,
        "pairs": pairs,
        "conflict_status": "potential, review the cited text",
    }
