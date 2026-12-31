"""API failure paths use deterministic model faults. Live generation is in test_live."""

from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError
from starlette.datastructures import Headers, UploadFile

from backend.config import RagSettings
from backend.errors import Problem
from backend.library import Library
from backend.rag import ollama, retrieval

CHAT = "/api/v1/chat"
THREADS = "/api/v1/conversations"
DOCS = "/api/v1/documents"
FACT = "The Rivergate bridge opened on 18 August 2017."
ASK = "When did the Rivergate bridge open?"


def upload(client, binary):
    r = client.post(DOCS, files={"file": ("Bridge.pdf", binary, "application/pdf")})
    assert r.status_code == 201
    return r.json()["id"]


def test_empty_library_skips_generation(client, monkeypatch):
    monkeypatch.setattr(ollama, "generate", lambda *a: pytest.fail("no evidence"))
    turn = client.post(CHAT, json={"question": ASK}).json()
    assert not turn["grounded"] and turn["citations"] == []
    assert turn["metrics"]["generation_ms"] == turn["metrics"]["retrieved"] == 0
    assert client.app.state.library.index.encoder is None


@pytest.mark.parametrize(
    "data",
    [
        {"question": "  "},
        {"question": "a", "top_k": 0},
        {"question": "a", "top_k": 11},
        {"question": "a", "history": ["injected answer"]},
    ],
)
def test_invalid_requests(client, data):
    assert client.post(CHAT, json=data).status_code == 422


def test_misconfigured_threshold():
    with pytest.raises(ValidationError):
        RagSettings(min_similarity=2, top_k=3, history_turns=2, context_bytes=1000)


def test_invalid_ids_and_scope(client, pdf):
    uid = upload(client, pdf(FACT))
    for key in ["conversation_id", "document_id"]:
        assert client.post(CHAT, json={"question": ASK, key: str(uuid4())}).status_code == 404
    turn = client.post(
        CHAT, json={"question": "Which planet is Jupiter?", "document_id": uid}
    ).json()
    cid = turn["conversation_id"]
    assert (
        client.post(
            CHAT, json={"question": ASK, "conversation_id": cid, "document_id": str(uuid4())}
        ).status_code
        == 409
    )


@pytest.mark.parametrize(
    "reply", ["The bridge opened in 1900. [MadeUp.pdf, p. 9]", FACT + " [p. 999]", ollama.DECLINE]
)
def test_reject_free_text_and_model_citations(client, pdf, monkeypatch, reply):
    upload(client, pdf(FACT))
    monkeypatch.setattr(ollama, "generate", lambda *a: reply)
    turn = client.post(CHAT, json={"question": ASK}).json()
    assert turn["metrics"]["evidence_count"] == 1
    assert not turn["grounded"] and not turn["citations"]
    assert "enough evidence" in turn["answer"]
    if reply:
        assert reply not in turn["answer"]


def test_history_pagination_and_cascade(client, pdf, monkeypatch):
    uid = upload(client, pdf(FACT))
    monkeypatch.setattr(ollama, "generate", lambda *a: FACT)
    turn = client.post(CHAT, json={"question": ASK, "document_id": uid}).json()
    assert turn["grounded"]
    cid = turn["conversation_id"]
    url = f"{THREADS}/{cid}"
    second = client.post(
        CHAT, json={"question": "Who is the president of Germany?", "conversation_id": cid}
    ).json()
    assert not second["grounded"]
    assert client.get(THREADS).json()[0]["turns"] == 2
    assert client.get(url + "?limit=1").json() == [second]
    assert client.get(url + "?limit=1&offset=1").json() == [turn]
    assert client.delete(f"{DOCS}/{uid}").status_code == 204
    assert client.get(url).status_code == 404
    with client.app.state.library.db.connect() as db:
        assert db.execute("SELECT count(*) FROM passage_fts").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM turns").fetchone()[0] == 0


def test_conversation_delete_does_not_delete_document(client, pdf):
    uid = upload(client, pdf(FACT))
    cid = client.post(CHAT, json={"question": "Which actors appear in Hamlet?"}).json()[
        "conversation_id"
    ]
    assert client.delete(f"{THREADS}/{cid}").status_code == 204
    assert client.delete(f"{THREADS}/{cid}").status_code == 404
    assert client.get(f"{DOCS}/{uid}").status_code == 200


def test_phase2_data_backfill_and_keyword_retrieval(cfg, pdf, monkeypatch):
    from io import BytesIO

    from fastapi.testclient import TestClient

    from backend.main import create_app

    store = Library(cfg)
    try:
        store.upload(
            UploadFile(
                BytesIO(pdf("Permit code A7129.")),
                filename="code.pdf",
                headers=Headers({"content-type": "application/pdf"}),
            )
        )
    finally:
        store.close()
    with TestClient(create_app(cfg)) as client:
        store = client.app.state.library
        monkeypatch.setattr(store.index, "query", lambda *args: [])
        with store.db.connect() as db:
            results = retrieval.retrieve(store, db, retrieval.resolve("A7129", None, []), 1)
            assert len(results) == 1 and results[0]["text"] == "Permit code A7129."


def test_source_mismatch_fails_closed(client, pdf):
    upload(client, pdf(FACT))
    with client.app.state.library.db.connect() as db:
        db.execute("UPDATE pages SET text='altered'")
    r = client.post(CHAT, json={"question": ASK})
    assert r.status_code == 503 and r.json()["error"]["code"] == "source_mismatch"
    assert client.get(THREADS).json() == []


def test_service_error_does_not_write_history(client, pdf, monkeypatch, cfg):
    upload(client, pdf(FACT))

    def fail(*args):
        raise Problem(503, "ollama_unavailable", "Cannot reach Ollama.")

    monkeypatch.setattr(ollama, "generate", fail)
    r = client.post(CHAT, json={"question": ASK})
    assert r.status_code == 503 and client.get(THREADS).json() == []
    log = (cfg.log_dir / "backend.log").read_text(encoding="utf-8")
    assert "ollama_unavailable" in log and ASK not in log and FACT not in log


@pytest.mark.parametrize(
    ("fault", "status"),
    [
        ("timeout", 504),
        ("refused", 503),
        ("model", 503),
        ("invalid", 502),
        ("truncated", 502),
        ("extra", 502),
    ],
)
def test_ollama_transport_errors(cfg, monkeypatch, fault, status):
    def send(self, request, **kwargs):
        assert request.url.host == "127.0.0.1" and request.url.path == "/api/generate"
        if fault == "timeout":
            raise httpx.ReadTimeout("Timeout")
        if fault == "refused":
            raise httpx.ConnectError("Offline")
        data = {"model": cfg.ollama.model, "done": True, "response": "bad json"}
        if fault == "truncated":
            data.update(done_reason="length", response='{"answer":"half"}')
        if fault == "extra":
            data["response"] = '{"answer":"invented","page":55}'
        return httpx.Response(404 if fault == "model" else 200, json=data, request=request)

    monkeypatch.setattr(httpx.Client, "send", send)
    with pytest.raises(Problem) as exc:
        ollama.generate(cfg.ollama, ASK, [FACT])
    assert exc.value.status == status
