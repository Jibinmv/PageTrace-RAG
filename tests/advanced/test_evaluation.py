"""Tests for score denominators, exact evidence, APIs and data quality."""

import csv
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.evaluation.benchmark import DATA
from backend.evaluation.metrics import Case, Reference, score, summarize
from backend.rag.pipeline import Trace
from backend.rag.retrieval import resolve, support
from backend.rag.schemas import Citation


def test_partial_matches_and_unsupported_answer():
    uid = uuid4()
    text = "The rate rose by 4 percent."

    def cite(page, quote):
        return Citation(
            document_id=uid,
            filename="Data.pdf",
            page_number=page,
            chunk_id=f"{uid}:{page}",
            start_char=0,
            end_char=len(quote),
            quote=quote,
        )

    fact = cite(1, text)
    unrelated = cite(2, "It was reviewed.")
    trace = Trace(
        hits=[
            {
                "document_id": str(uid),
                "page_number": c.page_number,
                "text": c.quote,
                "id": c.chunk_id,
            }
            for c in (unrelated, fact)
        ],
        context=[fact, unrelated],
    )
    case = Case(
        question="How did the rate change?",
        expected_answer="4 percent",
        references=[
            Reference(document_id=uid, page_number=1, evidence=text),
            Reference(document_id=uid, page_number=3, evidence="Another finding."),
        ],
    )
    turn = SimpleNamespace(
        answer=text + " [Data.pdf, p. 1]",
        citations=[fact],
        grounded=True,
        metrics=SimpleNamespace(retrieval_ms=12, generation_ms=100),
    )
    result = score(case, turn, trace, lambda *_: text)
    assert result["faithful"] and result["correct"] and result["rank"] == 2
    for metric in ("reciprocal_rank", "context_precision", "context_recall"):
        assert result[metric] == 0.5
    turn.answer = "The rate fell by 15 percent. [Data.pdf, p. 1]"
    score2 = score(case, turn, trace, lambda *_: text)
    assert not score2["faithful"] and not score2["correct"]
    summary = summarize([result | {"latency_ms": 100}, score2 | {"latency_ms": 300}])
    assert summary["median_latency_ms"] == 200 and summary["p95_latency_ms"] == 300
    assert summary["answer_accuracy"] == summary["extractive_faithfulness"] == 0.5
    assert summary["abstention_accuracy"] is None


def test_question_labels():
    corpus = json.loads((DATA / "corpus.json").read_text(encoding="utf-8"))
    questions = set()
    for name, count in (("questions.csv", 50), ("holdout.csv", 15)):
        with (DATA / name).open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        assert len(rows) == count
        for row in rows:
            assert row["question"] not in questions
            questions.add(row["question"])
            if row["document"]:
                assert row["evidence"] in corpus[row["document"]][int(row["page"]) - 1]
                assert row["expected_answer"] in row["evidence"]
            else:
                assert not row["expected_answer"] and not row["evidence"]


@pytest.mark.ollama
def test_evaluation_endpoint(library):
    client, ids, _ = library
    request = {
        "cases": [
            {
                "question": "When did the trial begin?",
                "expected_answer": "12 March 2023",
                "references": [
                    {
                        "document_id": ids[0],
                        "page_number": 1,
                        "evidence": "The trial began on 12 March 2023.",
                    }
                ],
            },
            {"question": "Who wrote the play Hamlet?"},
        ]
    }
    results = client.post("/api/v1/evaluations", json=request).raise_for_status().json()
    summary = results["summary"]
    assert summary["answerable"] == 1 and summary["questions"] == 2
    assert summary["hit_at_k"] == summary["answer_accuracy"] == summary["abstention_accuracy"] == 1
    assert summary["context_recall"] == summary["extractive_faithfulness"] == 1
    assert summary["median_latency_ms"] > 0
    assert client.get("/api/v1/conversations").json() == []
    request["cases"][0]["references"][0]["page_number"] = 3
    assert client.post("/api/v1/evaluations", json=request).status_code == 422


def test_unrelated_amount_is_rejected():
    query = resolve("What was the revenue of the transport network?", None, [])
    assert not support(query, "The transport network was built in 1990.", 0.91)
    assert support(query, "The transport network earned revenue of 14 million euros.", 0.91)


def test_time_of_day():
    assert support(
        resolve("When is the office open?", None, []), "The office is open at noon.", 0.86
    )
