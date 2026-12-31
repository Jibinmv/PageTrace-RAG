"""Measure retrieval separately from context selection, provenance and answer accuracy."""

import math
from statistics import mean, median
from time import perf_counter
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.errors import Problem
from backend.rag.pipeline import Trace, ask
from backend.rag.schemas import Question


class Reference(BaseModel):
    document_id: UUID
    page_number: int = Field(ge=1, le=2**31 - 1)
    evidence: str = Field(min_length=1, max_length=500)


class Case(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=500)
    references: list[Reference] = Field(default_factory=list, max_length=10)
    expected_answer: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def labels(self):
        if bool(self.references) != bool(self.expected_answer):
            raise ValueError("Provide evidence and an expected answer together.")
        return self


class Evaluation(BaseModel):
    cases: list[Case] = Field(min_length=1, max_length=50)
    top_k: int = Field(default=4, ge=1, le=10)


def norm(value):
    return " ".join(value.split()).casefold()


def relevant(ref, uid, number, text):
    return (
        str(ref.document_id) == str(uid)
        and ref.page_number == number
        and norm(ref.evidence) in norm(text)
    )


def score(case, turn, trace, read_page):
    gold = case.references
    ranks = [
        i
        for i, h in enumerate(trace.hits, 1)
        if any(relevant(r, h["document_id"], h["page_number"], h["text"]) for r in gold)
    ]
    context = trace.context
    matches = [
        {i for i, r in enumerate(gold) if relevant(r, s.document_id, s.page_number, s.quote)}
        for s in context
    ]
    citation = turn.citations[0] if turn.citations else None
    faithful = None
    if turn.grounded:
        faithful = False
        if citation and len(turn.citations) == 1 and citation in context:
            page = read_page(str(citation.document_id), citation.page_number)
            rendered = (
                " ".join(citation.quote.split())
                + f" [{citation.filename}, p. {citation.page_number}]"
            )
            faithful = (
                page[citation.start_char : citation.end_char] == citation.quote
                and turn.answer == rendered
            )
    correct = (
        bool(
            faithful
            and norm(case.expected_answer) in norm(citation.quote)
            and any(
                relevant(r, citation.document_id, citation.page_number, citation.quote)
                for r in gold
            )
        )
        if gold
        else not turn.grounded and not turn.citations
    )
    return {
        "question": case.question,
        "expected": case.expected_answer,
        "answer": turn.answer,
        "rank": min(ranks, default=None),
        "hit": bool(ranks) if gold else None,
        "reciprocal_rank": (1 / min(ranks) if ranks else 0) if gold else None,
        "context_precision": sum(bool(m) for m in matches) / max(1, len(matches)) if gold else None,
        "context_recall": len(set().union(*matches)) / len(gold) if gold else None,
        "faithful": faithful,
        "correct": correct,
        "grounded": turn.grounded,
        "retrieval_ms": turn.metrics.retrieval_ms,
        "generation_ms": turn.metrics.generation_ms,
        "citations": [c.model_dump(mode="json") for c in turn.citations],
        "retrieved": [
            {"document_id": h["document_id"], "page_number": h["page_number"], "chunk_id": h["id"]}
            for h in trace.hits
        ],
        "context": [c.model_dump(mode="json") for c in context],
        "references": [r.model_dump(mode="json") for r in gold],
    }


def summarize(rows):
    def avg(key, items):
        values = [r[key] for r in items if r[key] is not None]
        return round(mean(values), 4) if values else None

    times = sorted(r["latency_ms"] for r in rows)
    positive = [r for r in rows if r["expected"]]
    negative = [r for r in rows if not r["expected"]]
    return {
        "questions": len(rows),
        "answerable": len(positive),
        "answered": sum(r["grounded"] for r in rows),
        "hit_at_k": avg("hit", positive),
        "mrr": avg("reciprocal_rank", positive),
        "context_precision": avg("context_precision", positive),
        "context_recall": avg("context_recall", positive),
        "extractive_faithfulness": avg("faithful", rows),
        "answer_accuracy": avg("correct", positive),
        "abstention_accuracy": avg("correct", negative),
        "overall_accuracy": avg("correct", rows),
        "median_latency_ms": round(median(times), 2),
        "p95_latency_ms": times[math.ceil(0.95 * len(times)) - 1],
        "median_retrieval_ms": round(median(r["retrieval_ms"] for r in rows), 2),
    }


def evaluate(store, request: Evaluation, progress=None):
    def read_page(uid, number):
        return store.db.page(uid, number)["text"]

    for case in request.cases:
        for ref in case.references:
            if not norm(ref.evidence) or norm(ref.evidence) not in norm(
                read_page(str(ref.document_id), ref.page_number)
            ):
                raise Problem(
                    422, "invalid_reference", "Reference text was not found on the labelled page."
                )
    rows = []
    for case in request.cases:
        trace = Trace()
        start = perf_counter()
        turn = ask(
            store, Question(question=case.question, top_k=request.top_k), trace=trace, persist=False
        )
        latency = round(1000 * (perf_counter() - start), 2)
        row = score(case, turn, trace, read_page)
        row["latency_ms"] = latency
        rows.append(row)
        if progress:
            progress(len(rows), row)
    return {
        "model": store.cfg.ollama.model,
        "top_k": request.top_k,
        "summary": summarize(rows),
        "results": rows,
    }
