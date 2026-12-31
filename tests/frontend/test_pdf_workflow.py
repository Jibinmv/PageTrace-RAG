"""Trace two synthetic conversations from Streamlit upload to the original PDF bytes."""

import hashlib
import json
import logging
from datetime import datetime
from html import unescape
from io import BytesIO

import httpx
import pytest
from pypdf import PdfReader

from backend.config import ROOT, settings
from tests.frontend.test_pages import clean, click, goto, start
from tests.frontend.test_pages import server as server

FIXTURES = ROOT / "docs/phase6-qa"


def normal(text):
    return " ".join(text.split())


@pytest.mark.ollama
def test_uploaded_pdf_conversations(server, caplog, monkeypatch):
    monkeypatch.setenv("FOLIO_API_PORT", str(server.base_url.port))
    cfg = settings().ollama
    with httpx.Client(base_url=cfg.base_url, timeout=10, trust_env=False) as llm:
        version = llm.get("/api/version").raise_for_status().json()["version"]
        models = llm.get("/api/tags").raise_for_status().json()["models"]
        model = next(m for m in models if m["name"] == cfg.model)
    assert not server.get("documents").raise_for_status().json()
    assert not server.get("conversations").raise_for_status().json()
    files = {name: (FIXTURES / name).read_bytes() for name in ["Juniper.pdf", "Orchid.pdf"]}
    app = start()
    goto(app, 1)
    app.file_uploader[0].set_value([(n, b, "application/pdf") for n, b in files.items()]).run()
    click(app, "Upload and index")
    assert len(app.success) == 2
    docs = {d["filename"]: d for d in server.get("documents").raise_for_status().json()}
    assert set(docs) == set(files)
    pages = {}
    for name, raw in files.items():
        doc = docs[name]
        assert server.get(f"documents/{doc['id']}/file").raise_for_status().content == raw
        assert hashlib.sha256(raw).hexdigest() == doc["sha256"]
        reader = PdfReader(BytesIO(raw))
        assert doc["page_count"] == len(reader.pages) == 3
        for num, p in enumerate(reader.pages, 1):
            pages[name, num] = normal(p.extract_text())
    transcript = []
    caplog.set_level(logging.INFO, logger="httpx")

    def ask(question, filename, number, expected, cid=None):
        caplog.clear()
        app.chat_input[0].set_value(question).run()
        html = unescape(clean(app))
        requests = [
            r.getMessage()
            for r in caplog.records
            if r.name == "httpx" and f"POST {cfg.base_url}/api/generate " in r.getMessage()
        ]
        assert all("200 OK" in s for s in requests)
        active = app.session_state["thread"]
        if cid:
            assert active == cid
        turn = server.get(f"conversations/{active}").raise_for_status().json()[-1]
        assert turn["question"] == question and turn["answer"] in html
        metrics = turn["metrics"]
        assert len(requests) == int(metrics["generation_ms"] > 0)
        record = {"turn": turn, "ollama_http_200": len(requests)}
        if expected:
            assert len(requests) == 1 and turn["grounded"]
            (citation,) = turn["citations"]
            doc = docs[filename]
            assert citation["document_id"] == doc["id"] and citation["filename"] == filename
            assert citation["page_number"] == number
            quote = normal(citation["quote"])
            assert expected in quote
            assert turn["answer"] == f"{quote} [{filename}, p. {number}]"
            assert [k for k, v in pages.items() if quote in v] == [(filename, number)]
            assert [k for k, v in pages.items() if expected in v] == [(filename, number)]
            path = f"documents/{doc['id']}/pages/{number}"
            page = server.get(path).raise_for_status().json()["text"]
            assert page[citation["start_char"] : citation["end_char"]] == citation["quote"]
            ids = turn["retrieved_chunk_ids"]
            hits = server.get("workspace/chunks", params={"ids": ids}).raise_for_status().json()
            assert [h["id"] for h in hits] == ids
            hit = hits[ids.index(citation["chunk_id"])]
            assert hit["page_number"] == number and hit["document_id"] == doc["id"]
            assert citation["quote"] in hit["text"]
            record["cited_chunk_rank"] = hit["rank"]
            record["original_page_text"] = pages[filename, number]
            record["unique_page_and_offsets_verified"] = True
        else:
            assert not turn["grounded"] and turn["citations"] == []
        transcript.append(record)
        print(
            f"{question} -> {turn['answer']} | Ollama HTTP 200 x{len(requests)} | {metrics['total_ms']} ms",
            flush=True,
        )
        return active

    goto(app, 2)
    first = ask("Where is Project Juniper located?", "Juniper.pdf", 2, "Silver Pine Observatory")
    app = start()
    goto(app, 2)
    app.selectbox(key="history").select(first).run()
    assert "Silver Pine Observatory" in clean(app)
    ask("When did it launch?", "Juniper.pdf", 3, "17 September 2022", first)
    ask("Who is the director of Project Juniper?", None, None, None, first)
    click(app, "New chat")
    app.selectbox(key="scope_picker").select(docs["Orchid.pdf"]["id"]).run()
    second = ask("Where is Project Orchid located?", "Orchid.pdf", 3, "Amber Ridge Observatory")
    assert second != first
    ask("When did it launch?", "Orchid.pdf", 1, "9 February 2025", second)
    ask("Who is the director of Project Orchid?", None, None, None, second)
    threads = server.get("conversations").raise_for_status().json()
    assert {t["id"]: t["document_id"] for t in threads} == {
        first: None,
        second: docs["Orchid.pdf"]["id"],
    }
    for thread in threads:
        history = server.get(f"conversations/{thread['id']}").raise_for_status().json()
        assert len(history) == 3 and history == [
            r["turn"] for r in transcript if r["turn"]["conversation_id"] == thread["id"]
        ]
    counts = server.get("workspace/overview").raise_for_status().json()["counts"]
    assert counts == {"documents": 2, "processed": 2, "chunks": 6, "questions": 6}
    assert "<strong>6</strong>" in goto(app, 0)
    timestamp = datetime.now().astimezone()
    report = {
        "completed": timestamp.isoformat(),
        "ollama_version": version,
        "model": cfg.model,
        "model_digest": model["digest"],
        "documents": docs,
        "counts": counts,
        "threads": threads,
        "transcript": transcript,
    }
    target = ROOT / "logs" / f"phase6-qa-{timestamp:%Y%m%d-%H%M%S-%f}.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report, indent=2), encoding="utf8")
    print(target)
