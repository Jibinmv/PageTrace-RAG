"""Exercise the public OpenAPI inventory, including the two workspace views."""

from uuid import uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient

from backend.config import ROOT, settings
from backend.main import create_app


def file(text):
    with pymupdf.open() as doc:
        doc.new_page().insert_text((60, 60), text)
        return {"file": ("sample.pdf", doc.tobytes(), "application/pdf")}


@pytest.mark.ollama
def test_all_public_operations():
    target = ROOT / ".cache/phase6" / uuid4().hex
    cfg = settings(data_dir=target / "data", log_dir=target / "logs")
    with TestClient(create_app(cfg)) as api:
        paths = api.get("/openapi.json").raise_for_status().json()["paths"]
        expected = {(verb, path) for path, ops in paths.items() for verb in ops}
        actual = set()
        params = {}

        def use(verb, path, status=200, **kwargs):
            template = "/api/v1" + path if path != "/health" else path
            response = api.request(verb.upper(), template.format(**params), **kwargs)
            assert response.status_code == status, (verb, path, response.status_code)
            actual.add((verb, template))
            return response

        assert use("get", "/health").json()["chroma"] == "ok"
        assert use("get", "/workspace/overview").json()["counts"]["questions"] == 0
        doc = use(
            "post", "/documents", 201, files=file("Solar panels turn sunlight into electric power.")
        ).json()
        other = use(
            "post", "/documents", 201, files=file("The clinic runs a vaccination program.")
        ).json()
        params["document_id"] = doc["id"]
        scope = "/documents/{document_id}"
        assert len(use("get", "/documents").json()) == 2
        assert use("get", scope).json() == doc
        use("patch", scope, json={"title": "Energy"})
        assert use("get", scope + "/file").content.startswith(b"%PDF")
        params["page_number"] = 1
        assert "sunlight" in use("get", scope + "/pages/{page_number}").json()["text"]
        chunk = use("get", scope + "/chunks").json()[0]
        assert (
            use("get", "/workspace/chunks", params={"ids": [chunk["id"]]}).json()[0]["text"]
            == chunk["text"]
        )
        assert (
            use("post", "/search", json={"query": "solar electricity"}).json()[0]["id"]
            == chunk["id"]
        )
        assert use("post", scope + "/summary", json={"mode": "full"}).json()["points"]
        use("get", scope + "/information")
        ids = {"document_ids": [doc["id"], other["id"]]}
        assert use("post", "/compare", json=ids).json()["pairs"][0]["status"] == "compared"
        unknown = {"question": "Who discovered Saturn?"}
        assert not use("post", "/research", json=ids | unknown).json()["grounded"]
        assert (
            use("post", "/evaluations", json={"cases": [unknown]}).json()["summary"][
                "abstention_accuracy"
            ]
            == 1
        )
        turn = use("post", "/chat", json=unknown).json()
        assert not turn["grounded"]
        params["conversation_id"] = turn["conversation_id"]
        assert len(use("get", "/conversations").json()) == 1
        history = "/conversations/{conversation_id}"
        assert use("get", history).json() == [turn]
        counts = use("get", "/workspace/overview").json()["counts"]
        assert counts == {"documents": 2, "processed": 2, "chunks": 2, "questions": 1}
        use("delete", history, 204)
        use("delete", scope, 204)
        assert use("get", "/workspace/overview").json()["counts"] == {
            "documents": 1,
            "processed": 1,
            "chunks": 1,
            "questions": 0,
        }
        assert use("get", "/workspace/chunks", params={"ids": [chunk["id"]]}).json() == []
        assert actual == expected
        print(f"Exercised {len(actual)} OpenAPI operations on {len(paths)} paths")
