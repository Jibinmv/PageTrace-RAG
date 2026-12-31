"""Real PDFs, both local models, live Ollama and an independent page reader."""

from io import BytesIO
from time import perf_counter

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from backend.main import create_app


def ask(client, question, **kwargs):
    start = perf_counter()
    result = client.post("/api/v1/chat", json={"question": question, **kwargs})
    elapsed = perf_counter() - start
    assert result.status_code == 200, result.text
    turn = result.json()
    print(
        f"{question} => {turn['answer']} | HTTP {elapsed * 1000:.0f} ms | {turn['metrics']}",
        flush=True,
    )
    return turn


@pytest.mark.ollama
def test_real_chat_and_original_pages(cfg, pdf):
    files = {
        "Field Notes.pdf": pdf(
            "Maintenance is recorded in the service log. Technicians must replace the inlet filter every six months.",
            "",
            "Project Kestrel is located at the Cedar Valley Observatory.",
            "Project Kestrel launched on 14 April 2024.",
        ),
        "Other Mission.pdf": pdf(
            "Project Heron launched on 5 June 2020.",
            "Project Heron is located at the Grey Mountain Station.",
        ),
    }
    with TestClient(create_app(cfg)) as client:
        docs = {}
        for name, content in files.items():
            response = client.post(
                "/api/v1/documents", files={"file": (name, content, "application/pdf")}
            )
            assert response.status_code == 201, response.text
            docs[name] = response.json()["id"]
        first = ask(client, "Where is Project Kestrel located?", top_k=2)
        cid = first["conversation_id"]
        assert first["metrics"]["retrieved"] == 2

    with TestClient(create_app(cfg)) as client:
        follow = ask(client, "When did it launch?", conversation_id=cid)
        other = ask(
            client, "When did Project Heron launch?", document_id=docs["Other Mission.pdf"], top_k=1
        )
        interval = ask(client, "How often should the inlet filter be changed?")
        missing = ask(client, "Who is the director of Project Kestrel?", conversation_id=cid)
        unknown = ask(client, "What is the population of Argentina?")
        absent = ask(client, "Who invented the inlet filter?")
        for turn in (unknown, missing, absent):
            assert not turn["grounded"] and turn["citations"] == []
        assert follow["metrics"]["top_k"] == cfg.rag.top_k
        assert client.get(f"/api/v1/conversations/{cid}").json() == [first, follow, missing]
        for turn, filename, number, expected in [
            (first, "Field Notes.pdf", 3, "Cedar Valley Observatory"),
            (follow, "Field Notes.pdf", 4, "14 April 2024"),
            (other, "Other Mission.pdf", 1, "5 June 2020"),
            (interval, "Field Notes.pdf", 1, "every six months"),
        ]:
            assert turn["grounded"] and expected in turn["answer"]
            assert turn["metrics"]["generation_ms"] > 0
            assert f"[{filename}, p. {number}]" in turn["answer"]
            (citation,) = turn["citations"]
            assert citation["document_id"] == docs[filename] and citation["filename"] == filename
            assert citation["page_number"] == number
            pages = PdfReader(BytesIO(files[filename])).pages
            assert " ".join(citation["quote"].split()) in " ".join(
                pages[number - 1].extract_text().split()
            )
            assert all(
                expected not in p.extract_text() for i, p in enumerate(pages, 1) if i != number
            )
            page = client.get(f"/api/v1/documents/{docs[filename]}/pages/{number}").json()["text"]
            assert page[citation["start_char"] : citation["end_char"]] == citation["quote"]
            print(f"Verified with pypdf: {filename} page {number} ({expected})")
