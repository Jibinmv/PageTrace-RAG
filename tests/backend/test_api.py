import hashlib
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import create_app

DOCS = "/api/v1/documents"
SEARCH = "/api/v1/search"


def upload(client, data, name="notes.pdf", mime="application/pdf"):
    return client.post(DOCS, files={"file": (name, data, mime)})


def test_startup_and_empty_library(client):
    assert client.get("/health").json() == {"status": "ok", "sqlite": "ok", "chroma": "ok"}
    assert SEARCH in client.get("/openapi.json").json()["paths"]
    assert client.get(DOCS).json() == []
    assert client.post(SEARCH, json={"query": "weather"}).json() == []
    assert client.app.state.library.index.encoder is None


def test_full_document_lifecycle(client, make_pdf):
    binary = make_pdf("Orbits and planets. " * 30, "", "Water freezes at zero degrees.")
    response = upload(client, binary, "notes.PDF")
    assert response.status_code == 201, response.text
    doc = response.json()
    url = response.headers["location"]
    assert url == f"{DOCS}/{doc['id']}"
    assert doc["page_count"] == 3 and doc["chunk_count"] > 2
    assert doc["filename"] == "notes.PDF" and doc["title"] == "Research notes"
    assert doc["metadata"]["author"] == "A. Researcher"
    assert doc["sha256"] == hashlib.sha256(binary).hexdigest()
    assert doc["size_bytes"] == len(binary) and doc["created_at"].endswith("Z")
    assert client.get(url).json() == doc
    assert client.get(DOCS).json() == [doc]
    assert client.get(DOCS + "?offset=1").json() == []
    original = client.get(url + "/file")
    assert original.content == binary and original.headers["content-type"] == "application/pdf"
    assert client.get(url + "/pages/2").json()["text"] == ""
    assert client.get(url + "/pages/4").status_code == 404
    passages = client.get(url + "/chunks").json()
    assert len(passages) == doc["chunk_count"]
    assert {p["page_number"] for p in passages} == {1, 3}
    page = client.get(url + "/pages/1").json()
    assert "planets" in page["raw_text"]
    for p in passages[:-1]:
        assert p["document_id"] == doc["id"] and p["token_count"] <= 32
        assert page["text"][p["start_char"] : p["end_char"]] == p["text"]
    assert client.get(url + "/chunks?limit=1&offset=1").json() == passages[1:2]
    assert client.get(url + "/chunks?page=3").json() == [passages[-1]]
    assert upload(client, binary, "copy.pdf").status_code == 409
    changed = client.patch(url, json={"title": "  New title  "}).json()
    assert changed["title"] == "New title" and changed["metadata"]["title"] == doc["title"]
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    for suffix in ("", "/file", "/pages/1", "/chunks"):
        assert client.get(url + suffix).status_code == 404
    store = client.app.state.library
    with store.db.connect() as db:
        for table in ("documents", "originals", "pages", "chunks"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert store.index.collection.count() == 0


def test_validation_rejects_invalid_uploads_without_residue(client, make_pdf):
    pdf = make_pdf("Readable")
    cases = [
        ("file.txt", pdf, "application/pdf", 415, "extension"),
        ("../escape.pdf", pdf, "application/pdf", 400, "filename"),
        ("bad.pdf", pdf, "text/plain", 415, "media_type"),
        ("bad.pdf", b"", "application/pdf", 400, "empty_file"),
        ("bad.pdf", b"wrong", "application/pdf", 422, "invalid_pdf"),
        ("bad.pdf", b"%PDF-1.7\njunk\n%%EOF", "application/pdf", 422, "invalid_pdf"),
        ("bad.pdf", pdf[:-20], "application/pdf", 422, "invalid_pdf"),
        ("blank.pdf", make_pdf(""), "application/pdf", 422, "no_text"),
        ("locked.pdf", make_pdf("Secret", locked=True), "application/pdf", 422, "encrypted_pdf"),
    ]
    for name, data, mime, status, code in cases:
        r = upload(client, data, name, mime)
        assert (r.status_code, r.json()["error"]["code"]) == (status, code), r.text
    assert client.post(DOCS).status_code == 422
    repeated = [("file", ("x.pdf", pdf, "application/pdf"))] * 2
    assert client.post(DOCS, files=repeated).status_code == 400
    assert client.get(DOCS).json() == []
    assert client.app.state.library.index.collection.count() == 0


def test_file_and_stream_limits(cfg, make_pdf):
    with TestClient(create_app(cfg.model_copy(update={"max_upload_bytes": 100}))) as client:
        assert upload(client, make_pdf("hello")).status_code == 413
        assert upload(client, b"x" * 70000).status_code == 413
        body = iter(
            [
                b'--abc\r\nContent-Disposition: form-data; name="file"; filename="x.pdf"\r\n\r\n',
                b"X" * 70000,
                b"\r\n--abc--\r\n",
            ]
        )
        result = client.post(
            DOCS, content=body, headers={"Content-Type": "multipart/form-data; boundary=abc"}
        )
        assert result.status_code == 413, result.text


def test_invalid_parameters(client):
    assert client.get(DOCS + "/invalid-id").status_code == 422
    assert client.get(DOCS + "?limit=101").status_code == 422
    assert client.patch(f"{DOCS}/{uuid4()}", json={"title": "  "}).status_code == 422
    for payload in ({"query": " "}, {"query": "a", "top_k": 0}, {"query": "q", "top_k": 21}):
        assert client.post(SEARCH, json=payload).status_code == 422
    assert (
        client.post(SEARCH, json={"query": "text", "document_id": str(uuid4())}).status_code == 404
    )


def test_simultaneous_duplicate(client, make_pdf):
    pdf = make_pdf("Only one copy.")
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: upload(client, pdf), range(2)))
    assert sorted(r.status_code for r in responses) == [201, 409]
    assert len(client.get(DOCS).json()) == 1


def test_semantic_ranking_filter_and_restart(cfg, make_pdf):
    with TestClient(create_app(cfg)) as client:
        source = upload(
            client,
            make_pdf(
                "Baking bread uses flour and yeast.",
                "A physician treats sick patients in a hospital.",
            ),
        ).json()
        other = upload(client, make_pdf("Earth and Mars orbit the sun."), "space.pdf").json()
        assert client.patch(f"{DOCS}/{source['id']}", json={"title": "Health"}).status_code == 200
    with TestClient(create_app(cfg)) as client:
        payload = {"query": "Where does a doctor help people who are ill?", "top_k": 1}
        hits = client.post(SEARCH, json=payload).json()
        assert len(hits) == 1
        hit = hits[0]
        assert hit["document_id"] == source["id"] and hit["page_number"] == 2
        assert hit["title"] == "Health" and "physician" in hit["text"]
        assert 0 < hit["score"] <= 1
        filtered = client.post(SEARCH, json=payload | {"document_id": other["id"]}).json()
        assert len(filtered) == 1 and filtered[0]["filename"] == "space.pdf"
        assert client.delete(f"{DOCS}/{source['id']}").status_code == 204
        assert client.post(SEARCH, json=payload).json()[0]["document_id"] == other["id"]


def test_interrupted_indexing_rolls_back_and_recovers(cfg, make_pdf, monkeypatch):
    with TestClient(create_app(cfg), raise_server_exceptions=False) as client:
        store = client.app.state.library
        original = store.index.add

        def interrupted(rows):
            original(rows)
            raise RuntimeError("test-injected failure")

        with monkeypatch.context() as patch:
            patch.setattr(store.index, "add", interrupted)
            result = upload(client, make_pdf("Failed import."))
        assert result.status_code == 500 and "test-injected" not in result.text
        assert store.index.collection.count() == 0
        assert client.get(DOCS).json() == []
        assert client.post(SEARCH, json={"query": "import"}).json() == []
        assert store.index.collection.count() == 0
        item = upload(client, make_pdf("Preserve this report.")).json()
        store.index.collection.delete(where={"document_id": item["id"]})
        assert store.index.collection.count() == 0
    with TestClient(create_app(cfg)) as client:
        assert client.post(SEARCH, json={"query": "report"}).json()[0]["document_id"] == item["id"]


def test_delete_failure_restores_index(cfg, make_pdf, monkeypatch):
    with TestClient(create_app(cfg), raise_server_exceptions=False) as client:
        url = upload(client, make_pdf("Doctors and nurses.")).headers["location"]
        collection = client.app.state.library.index.collection
        original = collection.delete

        def interrupt(**kwargs):
            original(**kwargs)
            raise RuntimeError("Interrupted after Chroma deletion")

        with monkeypatch.context() as patch:
            patch.setattr(collection, "delete", interrupt)
            assert client.delete(url).status_code == 500
        assert client.get(url).status_code == 200
        assert collection.count() == 1
        assert client.post(SEARCH, json={"query": "nurses"}).json()[0]["page_number"] == 1


def test_chunk_cap_and_input_length(cfg, make_pdf):
    with TestClient(create_app(cfg.model_copy(update={"max_chunks": 1}))) as client:
        assert upload(client, make_pdf("test " * 45)).status_code == 413
        result = upload(client, make_pdf("An ordinary page."))
        assert result.status_code == 201
        assert client.post(SEARCH, json={"query": "test " * 255}).status_code == 422
        assert client.get(result.headers["location"] + "/pages/0").status_code == 422
