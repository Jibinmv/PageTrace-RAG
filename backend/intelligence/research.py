"""Multi-document, multi-part research with auditable evidence and numerical comparisons."""

import re
from decimal import Decimal
from itertools import combinations

from backend.intelligence.comparison import classify
from backend.intelligence.evidence import HEADING, Source, terms, vectors
from backend.intelligence.extraction import DATE, NUMBER
from backend.intelligence.summary import choose_lead
from backend.rag import retrieval
from backend.rag.pipeline import NO_EVIDENCE

GENERIC = re.compile(
    r"\b(?:compare|contrast|explain|discuss|summari[sz]e|reports?|documents?|sources?|"
    r"papers?|studies|both|across|between|differences?|differ|similarities|similar|"
    r"agreements?|disagree|findings?|evidence|regarding|related to|show|say)\b",
    re.I,
)


def topics(request):
    if request.aspects:
        return request.aspects
    parts = re.split(
        r"[?;]\s*|\s+and\s+(?=what|how|when|where|which|why|who)", request.question, flags=re.I
    )
    return [t.strip() for t in parts if t.strip()][:4] or [request.question]


def numeric_gap(left, right):
    """Only compare the same one-number statement. Never mix units, entities or periods."""
    a, b = left.casefold(), right.casefold()
    if DATE.search(a) or DATE.search(b) or NUMBER.sub("#", a) != NUMBER.sub("#", b):
        return None
    values = [NUMBER.findall(s) for s in (a, b)]
    if any(len(x) != 1 for x in values):
        return None
    values = [x[0] for x in values]
    units = [re.sub(r"[-+0-9.,\s]", "", s) for s in values]
    if units[0] != units[1]:
        return None
    amounts = [
        Decimal(re.search(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?", s)[0].replace(",", "")) for s in values
    ]
    unit = "percentage points" if units[0] in {"%", "percent"} else units[0]
    return f"{abs(amounts[0] - amounts[1]):f} {unit}".strip()


def collect(store, db, uid, topic, k):
    query_text = GENERIC.sub(" ", topic).strip()
    if not terms(query_text):
        return []
    query = retrieval.resolve(query_text, uid, [])
    hits = retrieval.retrieve(store, db, query, k)
    selected = retrieval.select(store, db, query, hits)
    findings = []
    for citation in selected[:2]:
        item = Source(**citation.model_dump(mode="json", exclude={"chunk_id"}))
        # An initial section heading is sometimes part of the first chunk.
        heading = HEADING.match(item.quote)
        if heading:
            rest = item.quote[heading.end() :].lstrip()
            if not rest:
                continue
            item.start_char += len(item.quote) - len(rest)
            item.quote = rest
        findings.append(item)
    return findings


def relationships(store, findings):
    if len(findings) < 2:
        return []
    matrix = vectors(store, [f.text for f in findings])
    links = []
    for i, j in combinations(range(len(findings)), 2):
        a, b = findings[i], findings[j]
        if a.document_id == b.document_id:
            continue
        score = float(matrix[i] @ matrix[j])
        if score < 0.6:
            continue
        category, reason = classify(a.text, b.text, score)
        links.append(
            {
                "category": category,
                "reason": reason,
                "sources": [a, b],
                "absolute_gap": numeric_gap(a.text, b.text) if category == "conflicts" else None,
            }
        )
    return links


def research(store, request):
    ids = [str(doc) for doc in request.document_ids]
    docs = {uid: store.db.get(uid).filename for uid in ids}
    notes = []
    with store.db.connect() as db:
        for topic in topics(request):
            findings = []
            for uid in ids:
                findings.extend(collect(store, db, uid, topic, request.top_k))
            links = relationships(store, findings)
            notes.append(
                {
                    "topic": topic,
                    "findings": findings,
                    "relationships": links,
                    "missing_documents": [
                        uid for uid in ids if not any(s.document_id == uid for s in findings)
                    ],
                }
            )
    all_facts = [s for note in notes for s in note["findings"]]
    lead = choose_lead(store, request.question, all_facts) if all_facts else None
    lines = ["# Research report", "", request.question, ""]
    if lead:
        lines.extend(["## Key finding", lead.cited, ""])
    answers = []
    for note in notes:
        lines.extend(["## " + note["topic"], ""])
        cited = [s.cited for s in note["findings"]]
        if not cited:
            cited = [NO_EVIDENCE]
        conclusions = []
        for link in note["relationships"]:
            a, b = link["sources"]
            label = {
                "conflicts": "Possible conflict",
                "differences": "Difference",
                "similarities": "Agreement",
            }[link["category"]]
            conclusion = f"{label} — {link['reason']}"
            if link["absolute_gap"]:
                conclusion += f". Absolute gap of {link['absolute_gap']}"
            conclusion += f" [{a.filename}, p. {a.page_number}] [{b.filename}, p. {b.page_number}]"
            conclusions.append(conclusion)
        lines.extend("- " + c for c in cited + conclusions)
        if note["missing_documents"]:
            names = ", ".join(docs[i] for i in note["missing_documents"])
            lines.append(f"- No matching evidence found in {names}.")
        lines.append("")
        answers.append(" ".join(cited + conclusions))
    lines.extend(["## Documents reviewed", *["- " + name for name in docs.values()]])
    return {
        "question": request.question,
        "grounded": bool(all_facts),
        "answer": "\n\n".join(answers),
        "model_highlight": lead,
        "notes": notes,
        "findings": all_facts,
        "documents": docs,
        "report_markdown": "\n".join(lines),
    }
