"""Page-based evidence. All displayed prose retains a verbatim, offset-addressable source."""

import re
from collections import Counter
from dataclasses import dataclass
from itertools import batched

import numpy as np
from pydantic import BaseModel

from backend.rag.controls import looks_like_instruction
from backend.rag.retrieval import root, words


class Source(BaseModel):
    document_id: str
    filename: str
    page_number: int
    start_char: int
    end_char: int
    quote: str

    @property
    def text(self):
        return " ".join(self.quote.split())

    @property
    def cited(self):
        return f"{self.text} [{self.filename}, p. {self.page_number}]"


@dataclass
class Section:
    heading: str
    facts: list[Source]


HEADING = re.compile(
    r"(?im)^(?:#{1,4}[ \t]+[^\n]{1,84}|(?:chapter|section)[ \t]+[\w.:-]+[^.\n]{0,70}|"
    r"\d+(?:\.\d+)*[.)][ \t]+[A-Za-z][^.\n]{1,65}|(?-i:[A-Z][A-Z &/-]{4,60})|"
    r"abstract|introduction|background|objectives?|methods?|methodology|results?|"
    r"findings|discussion|conclusions?|recommendations?|limitations|executive summary|"
    r"risks?|references|overview|summary|next steps|outcomes?|budget|scope):?$"
)
SENTENCE = re.compile(
    r".+?(?:[.!?](?<!Dr\.)(?<!Mr\.)(?<!Ms\.)(?<!Prof\.)(?=\s|\Z)|\n{2,}|\n(?=[•*-]\s)|\Z)", re.S
)
SIGNAL = re.compile(
    r"\b(?:findings?|result|increased?|reduced?|improved?|decreased?|saved|"
    r"achieved?|recommend\w*|risk|should|must|concluded?|impact|target|cost)\b|[%$]",
    re.I,
)


def spans(text, lo, hi, uid, filename, number):
    for m in SENTENCE.finditer(text, lo, hi):
        segment = m[0]
        # Split unusually long unpunctuated blocks near word boundaries.
        start = m.start()
        while segment:
            cut = len(segment)
            if cut > 550:
                cut = max(segment.rfind(" ", 0, 550), segment.rfind("\n", 0, 550))
                if cut < 150:
                    cut = 550
            quote = segment[:cut].strip()
            if quote and any(c.isalnum() for c in quote) and not looks_like_instruction(quote):
                pos = start + segment.index(quote)
                yield Source(
                    document_id=uid,
                    filename=filename,
                    page_number=number,
                    start_char=pos,
                    end_char=pos + len(quote),
                    quote=quote,
                )
            segment = segment[cut:]
            start += cut


def sections(store, uid):
    doc = store.db.get(uid)
    groups = []
    active = None
    has_headings = False
    with store.db.connect() as db:
        for row in db.execute(
            "SELECT page_number,text FROM pages WHERE document_id=? ORDER BY page_number", (uid,)
        ):
            page, text = row
            if not text:
                continue
            if active is None or not has_headings:
                active = Section(f"Page {page}", [])
                groups.append(active)
            pos = 0
            for match in HEADING.finditer(text):
                active.facts.extend(spans(text, pos, match.start(), uid, doc.filename, page))
                has_headings = True
                active = Section(match[0].lstrip("# "), [])
                groups.append(active)
                pos = match.end()
            active.facts.extend(spans(text, pos, len(text), uid, doc.filename, page))
    return [s for s in groups if s.facts]


def terms(text):
    return {root(w) for w in words(text) if len(w) > 2}


def shortlist(facts, limit):
    """Keep salient sentences from successive regions, including the end of long files."""
    if len(facts) <= limit:
        return facts
    freq = Counter(w for fact in facts for w in terms(fact.text))

    def value(fact):
        tokens = terms(fact.text)
        return (
            sum(freq[t] for t in tokens) / max(1, len(tokens)) ** 0.5
            + int(bool(SIGNAL.search(fact.text)))
            + int(any(c.isdigit() for c in fact.text))
        )

    return [
        max(facts[i * len(facts) // limit : (i + 1) * len(facts) // limit], key=value)
        for i in range(limit)
    ]


def vectors(store, texts):
    # Use the already-loaded CPU encoder. Keep complete quotes even when ranking
    # very long sentences on a prefix within the model's input window.
    def bounded(text):
        ids = store.chunker.tokenizer.encode(text, add_special_tokens=False).offsets
        return text if len(ids) <= 245 else text[: ids[244][1]]

    return np.vstack(
        [
            store.index.encode([bounded(t) for t in group])
            for group in batched(texts, store.cfg.batch_size)
        ]
    )


def rank(store, facts, limit, mode="full"):
    if not facts:
        return []
    facts = shortlist(facts, 128)
    matrix = vectors(store, [s.text for s in facts])
    centre = matrix.mean(axis=0)
    scores = matrix @ centre / max(float(np.linalg.norm(centre)), 1e-6)
    if mode in {"executive", "key_points"}:
        focus = (
            "Decisions, impact, main outcomes, risks and recommendations"
            if mode == "executive"
            else "Principal findings, measured results and important facts"
        )
        scores = 0.5 * scores + 0.5 * (matrix @ vectors(store, [focus])[0])
        for i, f in enumerate(facts):
            if SIGNAL.search(f.text):
                scores[i] += 0.22
            if mode == "key_points" and any(c.isdigit() for c in f.text):
                scores[i] += 0.12
    chosen = []
    # Reward centrality and penalize redundancy.
    while len(chosen) < min(limit, len(facts)):
        i = int(np.argmax(scores))
        if not np.isfinite(scores[i]):
            break
        chosen.append(facts[i])
        similarity = matrix @ matrix[i]
        scores -= 0.24 * np.maximum(0, similarity)
        scores[similarity > 0.94] = -np.inf
        scores[i] = -np.inf
    return chosen
