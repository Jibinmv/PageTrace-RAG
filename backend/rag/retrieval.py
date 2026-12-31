"""Combine Chroma and SQLite BM25 ranks, then score page-local evidence."""

import re
from dataclasses import dataclass, field
from itertools import batched

import numpy as np

from backend.errors import Problem
from backend.rag.controls import looks_like_instruction
from backend.rag.schemas import Citation

STOP = set(
    """a an and are as at about by can could did do does for from had has have how
i in is it its many me much of on or please should tell that the their them there these
they this those to us was were what when where which who why will with would you your
name document pdf according given also then more again explain describe list provide show
find give state summarize whose""".split()
)
FOLLOW = re.compile(
    r"\b(it|its|this|that|they|their|those|them|he|she|his|her|there)\b"
    r"|^(and |what about |how about |when\?|where\?|why\?)",
    re.I,
)
TIME = re.compile(
    r"\b(?:\d{1,4}|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"january|february|march|april|may|june|july|august|september|october|"
    r"november|december|annual\w*|monthly|weekly|daily|every|before|after|"
    r"morning|afternoon|evening|night|midnight|noon|sunrise|sunset|dawn|dusk|"
    r"spring|summer|autumn|winter|hourly|quarterly|yearly|weekends?|weekdays?|"
    r"one|two|three|four|five|six|seven|eight|nine|ten)\b",
    re.I,
)
FINANCIAL = re.compile(
    r"\b(?:costs?|prices?|revenue|turnover|income|salar(?:y|ies)|profit|wages?|"
    r"funding|budget|expenditure|fees?|fares?|expenses?)\b",
    re.I,
)
AMOUNT = re.compile(
    r"[$£€₹¥%]|\b(?:usd|inr|eur|gbp|dollars?|euros?|pounds?|rupees?|percent|"
    r"million|billion|thousand|free|no charge)\b",
    re.I,
)


def words(text):
    return [w for w in re.findall(r"[^\W_]+", text) if w.casefold() not in STOP]


def root(word):
    word = word.casefold()
    for suffix in ("ing", "ed", "s"):
        if word.endswith(suffix) and len(word) > len(suffix) + 3:
            return word[: -len(suffix)]
    return word


@dataclass
class Query:
    question: str
    search: str
    uid: str | None
    anchors: set[str]
    # Lifetime is a single retrieval. Never cache private questions across requests.
    vector: np.ndarray | None = field(default=None, repr=False, compare=False)


def resolve(question, uid, history):
    prior = [turn for turn in history if turn.grounded]
    anchors = set()
    search = question
    if prior and (
        FOLLOW.search(question)
        or (len(words(question)) <= 1 and not any(w[0].isupper() for w in words(question)))
    ):
        last = prior[0]
        uid = uid or str(last.citations[0].document_id)
        prior = [t for t in prior if str(t.citations[0].document_id) == uid]
        names = []
        for turn in prior:
            mentioned = {w.casefold() for w in words(turn.question)}
            names = [
                w
                for w in words(turn.citations[0].quote)
                if w[0].isupper() and w.casefold() in mentioned
            ]
            if names:
                break
        topic = names[:5] or words(last.question)[:5]
        anchors = {root(w) for w in topic}
        subject = " ".join(topic)
        # Resolve the reference before generation. Passing multiple raw questions
        # to a small model can make it answer the earlier one instead.
        search, count = re.subn(
            r"\b(its|their|his|it|they|them|he|she|her)\b",
            lambda m: subject + ("'s" if m[0].lower() in {"its", "their", "his"} else ""),
            question,
            count=1,
            flags=re.I,
        )
        if not count:
            search = f"{subject}: {question}"
    return Query(question, search, uid, anchors)


def retrieve(store, db, query: Query, k: int):
    """Reciprocal rank fusion with a bounded candidate pool."""
    pool = max(8, k * 3)
    dense = []
    if store.index.collection.count():
        query.vector = store.index.encode([query.search])
        dense = store.index.query(db, query.search, pool, query.uid, query.vector)
    terms = list(dict.fromkeys(w.casefold() for w in words(query.search)))[:24]
    sparse = []
    if terms:
        expression = " OR ".join(f'"{word}"' for word in terms)
        sparse = db.execute(
            """
            SELECT c.*,d.filename FROM passage_fts f JOIN chunks c ON c.id=f.chunk_id
            JOIN documents d ON d.id=c.document_id
            WHERE passage_fts MATCH ? AND (? IS NULL OR c.document_id=?)
            ORDER BY bm25(passage_fts) LIMIT ?
        """,
            (expression, query.uid, query.uid, pool),
        ).fetchall()
    scores, by_id = {}, {}
    for results in (dense, sparse):
        for rank, row in enumerate(results, 1):
            key = row["id"]
            scores[key] = scores.get(key, 0) + 1 / (60 + rank)
            by_id.setdefault(key, dict(row))
    return [by_id[key] for key in sorted(scores, key=scores.get, reverse=True)[:k]]


def sentences(hit, page):
    """Discard fragments cut by chunk boundaries, preserving exact offsets."""
    text = hit["text"]
    base = hit["start_char"]
    if page[base : hit["end_char"]] != text:
        raise Problem(503, "source_mismatch", "Stored page and passage do not match.")
    for match in re.finditer(r".+?(?:[.!?](?=\s|$)|\n{2,}|\Z)", text, re.S):
        quote = match[0].strip()
        if not quote or len(quote.encode()) > 650:
            continue
        start = base + match.start() + match[0].index(quote)
        end = start + len(quote)
        if start == base and base and not page[:base].rstrip().endswith((".", "!", "?")):
            continue
        if end == hit["end_char"] and end < len(page) and quote[-1] not in ".!?":
            continue
        yield Citation(
            document_id=hit["document_id"],
            filename=hit["filename"],
            page_number=hit["page_number"],
            chunk_id=hit["id"],
            start_char=start,
            end_char=end,
            quote=quote,
        )


def support(query, quote, similarity):
    """Conservative relevance filters. Entity matches alone do not establish an attribute."""
    q = query.question
    if looks_like_instruction(q) or looks_like_instruction(quote):
        return False
    tokens = words(q)
    facts = {root(w) for w in words(quote)}
    names = {root(w) for w in tokens if w[0].isupper() or w.isdigit()}
    if names and not names.issubset(facts):
        return False
    if query.anchors and not query.anchors.issubset(facts):
        return False
    # A year or an unrelated quantity is not evidence for a financial amount.
    if FINANCIAL.search(q) and re.search(r"\b(?:how much|what|amount)\b", q, re.I):
        without_years = re.sub(r"\b(?:19|20)\d{2}\b", "", quote)
        if not AMOUNT.search(quote) and not (
            FINANCIAL.search(quote) and re.search(r"\d", without_years)
        ):
            return False
        if similarity < 0.65 and not FINANCIAL.search(quote):
            return False
    if re.search(r"\b(when|date|how often|how long)\b", q, re.I) and not TIME.search(quote):
        return False
    if re.search(r"\b(how many|how much)\b", q, re.I) and not re.search(
        r"\d|\b(one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million)\b",
        quote,
        re.I,
    ):
        return False
    if re.match(r"who\b", q, re.I) and tokens:
        # A shared noun does not show that a particular action was performed.
        predicate = tokens[0].casefold()
        if predicate.endswith(("ed", "ing")) and root(predicate) not in facts:
            return False
    mentioned = {root(w) for w in words(quote) if w[0].isupper()}
    focus = {root(w) for w in tokens} - names - query.anchors - mentioned
    matched = len(facts.intersection(focus))
    # With weak semantic similarity, a shared subject can mask a missing
    # attribute. Require a majority of the remaining content terms.
    if focus and similarity < 0.60 and 2 * matched <= len(focus):
        return False
    if focus and not matched and similarity < 0.72:
        return False
    return True


def select(store, db, query, hits):
    """Rerank short evidence spans with the existing MiniLM encoder and lexical overlap."""
    if looks_like_instruction(query.question):
        return []
    cfg = store.cfg
    terms = {root(w) for w in words(query.search)}
    candidates = {}
    pages = {}
    for hit in hits:
        key = (hit["document_id"], hit["page_number"])
        if key not in pages:
            pages[key] = db.execute(
                "SELECT text FROM pages WHERE document_id=? AND page_number=?", key
            ).fetchone()
        row = pages[key]
        if not row:
            raise Problem(503, "source_mismatch", "The cited page is unavailable.")
        for source in sentences(hit, row["text"]):
            overlap = len(terms & {root(w) for w in words(source.quote)}) / max(1, len(terms))
            candidates.setdefault(source.quote, (overlap, source))
    if not candidates:
        return []
    ranked = sorted(candidates.values(), key=lambda pair: pair[0], reverse=True)[:32]
    qvec = (query.vector if query.vector is not None else store.index.encode([query.search]))[0]
    results = []
    for batch in batched(ranked, cfg.batch_size):
        vectors = store.index.encode([s.quote for _, s in batch])
        for (overlap, source), sim in zip(batch, vectors @ qvec, strict=True):
            if sim >= cfg.rag.min_similarity and support(query, source.quote, sim):
                results.append((float(sim) * 0.7 + overlap * 0.3, source))
    results.sort(key=lambda item: item[0], reverse=True)
    budget = min(
        cfg.rag.context_bytes,
        cfg.ollama.num_ctx - cfg.ollama.num_predict - 360 - len(query.search.encode()),
    )
    selected = []
    for score, source in results:
        size = len(source.quote.encode()) + 8
        if score < results[0][0] - 0.12 or len(selected) >= 4:
            break
        if size <= budget:
            selected.append(source)
            budget -= size
    return selected
