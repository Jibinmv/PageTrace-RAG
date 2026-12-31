"""Run actual Streamlit controls against a temporary loopback FastAPI process."""

import socket
import time
import tomllib
from threading import Thread
from uuid import uuid4

import httpx
import pymupdf
import pytest
import uvicorn
from streamlit.testing.v1 import AppTest

from backend.config import ROOT, settings
from backend.main import create_app


@pytest.fixture(scope="module")
def server():
    folder = ROOT / ".cache" / "frontend-tests" / uuid4().hex
    cfg = settings(data_dir=folder / "data", log_dir=folder / "logs")
    svc = uvicorn.Server(
        uvicorn.Config(create_app(cfg), log_config=None, ws="none", access_log=False)
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = Thread(target=svc.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 45
            while not svc.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert svc.started
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}/api/v1/", trust_env=False, timeout=60
            ) as api:
                yield api
        finally:
            svc.should_exit = True
            thread.join(timeout=20)


def pdf(*pages):
    with pymupdf.open() as doc:
        for content in pages:
            assert doc.new_page().insert_textbox((40, 40, 550, 780), content, fontsize=12) >= 0
        return doc.tobytes()


def clean(app):
    assert not app.exception, [x.message for x in app.exception]
    assert not app.error, [x.value for x in app.error]
    return "\n".join(el.value for el in app.get("html"))


def start():
    return AppTest.from_file(str(ROOT / "frontend/app.py"), default_timeout=210).run()


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    return clean(app)


def goto(app, n):
    app.button(key=f"nav_{n}").click().run()
    return clean(app)


def test_unreachable(monkeypatch):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        monkeypatch.setenv("FOLIO_API_PORT", str(sock.getsockname()[1]))
        app = start()
        assert not app.exception and "Cannot connect" in app.error[0].value


def test_theme_configuration():
    config = tomllib.loads((ROOT / ".streamlit/config.toml").read_text(encoding="utf8"))
    assert config["client"]["toolbarMode"] == "viewer"
    assert config["server"]["address"] == "127.0.0.1"
    theme = config["theme"]
    for key in ("primaryColor", "backgroundColor", "textColor"):
        assert theme["light"][key] != theme["dark"][key]


@pytest.fixture(scope="module")
def library(server):
    with pytest.MonkeyPatch.context() as env:
        env.setenv("FOLIO_API_PORT", str(server.base_url.port))
        app = start()
        assert "No activity yet" in clean(app)
        click(app, "Upload PDFs")
        a = pdf(
            "Overview\nMira Patel led the study at Arbor Institute. The trial began on 12 March 2023. The pilot uses smart meters.",
            "Methods\nLoad shifting means moving demand to quieter periods. The pilot covered 48 buildings.",
            "Results\nEnergy use decreased by 18 percent. Heating costs fell by 7 percent. The board recommends extending the pilot.",
        )
        b = pdf(
            "Overview\nThe pilot uses smart meters. The study was reviewed in Oslo.",
            "Results\nEnergy use decreased by 24 percent. Heating costs fell by 7 percent. The team recommends new sensors.",
        )
        c = pdf(
            "Project Kestrel is located at the Cedar Valley Observatory.",
            "Project Kestrel launched on 14 April 2024.",
        )
        app.file_uploader[0].set_value(
            [
                (name, payload, "application/pdf")
                for name, payload in [
                    ("Baseline.pdf", a),
                    ("Review.pdf", b),
                    ("Notes.pdf", c),
                    ("Duplicate.pdf", b),
                ]
            ]
        ).run()
        click(app, "Upload and index")
        assert len(app.success) == 3 and any("already" in x.value for x in app.warning)
        ids = {d["filename"]: d["id"] for d in server.get("documents").json()}
        assert len(ids) == 3
        yield ids


def test_dashboard_and_documents(library, server):
    app = start()
    home = clean(app)
    assert "Baseline.pdf" in home and "Installed" in home
    assert "Indexed chunks" in home and "<strong>7</strong>" in home
    goto(app, 1)
    app.selectbox[0].select(library["Baseline.pdf"]).run()
    app.toggle[0].set_value(True).run()
    assert "Arbor Institute" in clean(app)
    assert "12 March 2023" in click(app, "Extract key information")
    assert app.json and app.link_button
    assert server.get(app.link_button[0].proto.url).content.startswith(b"%PDF")


@pytest.mark.ollama
def test_chat_and_reopen(library, server):
    from backend.rag.schemas import Turn

    app = start()
    goto(app, 2)
    app.selectbox(key="scope_picker").select(library["Notes.pdf"]).run()
    app.chat_input[0].set_value("Where is Project Kestrel located?").run()
    assert "Cedar Valley Observatory" in clean(app)
    cid = app.session_state["thread"]
    old = server.get(f"conversations/{cid}").json()[0]
    ids = old.pop("retrieved_chunk_ids")
    assert Turn.model_validate(old).retrieved_chunk_ids == []
    actual = server.get("workspace/chunks", params={"ids": ids}).json()
    assert [item["id"] for item in actual] == ids
    app.toggle[0].set_value(True).run()
    assert "Rank 1" in clean(app)
    goto(app, 0)
    assert "Cedar Valley Observatory" in goto(app, 2)
    app.chat_input[0].set_value("When did it launch?").run()
    assert "14 April 2024" in clean(app) and "Notes.pdf, p. 2" in clean(app)
    assert app.session_state["thread"] == cid
    app = start()
    goto(app, 2)
    app.selectbox(key="history").select(cid).run()
    assert "14 April 2024" in clean(app)
    app.toggle[1].set_value(True).run()
    assert "Rank 1" in clean(app)
    assert "14 April 2024" not in click(app, "New chat")
    assert server.get("workspace/overview").json()["counts"]["questions"] == 2
    assert "When did it launch?" in goto(app, 0)


@pytest.mark.ollama
@pytest.mark.parametrize("mode", ["full", "sections", "key_points", "executive"])
def test_summaries(library, mode):
    app = start()
    goto(app, 3)
    app.selectbox[0].select(library["Baseline.pdf"]).run()
    app.radio[0].set_value(mode).run()
    assert "Baseline.pdf" in click(app, "Generate summary")
    assert app.session_state["brief"][1]["mode"] == mode and app.get("download_button")


def test_comparison(library):
    app = start()
    goto(app, 4)
    app.multiselect[0].set_value(
        [library[n] for n in ("Baseline.pdf", "Review.pdf", "Notes.pdf")]
    ).run()
    content = click(app, "Compare documents")
    assert len(app.selectbox[0].options) == 3
    assert "18 percent" in content and "24 percent" in content
    assert "smart meters" in content and "Possible conflicts" in app.tabs[2].label


@pytest.mark.ollama
def test_research(library):
    app = start()
    goto(app, 5)
    app.multiselect[0].set_value([library[n] for n in ("Baseline.pdf", "Review.pdf")]).run()
    app.text_area[0].set_value(
        "How much did energy use decrease? How much did heating costs fall?"
    ).run()
    content = click(app, "Generate report")
    assert "6 percentage points" in content and "Review.pdf, p. 2" in content
    assert app.get("download_button") and "Research notes" in app.tabs[1].label


@pytest.mark.ollama
def test_evaluation(library):
    app = start()
    content = goto(app, 6)
    assert "Faithfulness" in content and app.progress and app.get("download_button")
    app.radio[0].set_value("Live evaluation").run()
    app.selectbox[0].select(library["Baseline.pdf"]).run()
    app.text_input[0].set_value("When did the trial begin?")
    app.text_input[1].set_value("12 March 2023")
    app.text_area[0].set_value("The trial began on 12 March 2023.").run()
    assert "Correct" in click(app, "Evaluate question")
    assert app.session_state["live_eval"][1]["summary"]["extractive_faithfulness"] == 1


def test_delete(library, server):
    name = "Temporary.pdf"
    doc = (
        server.post(
            "documents",
            files={"file": (name, pdf("This document is temporary."), "application/pdf")},
        )
        .raise_for_status()
        .json()
    )
    app = start()
    goto(app, 1)
    app.selectbox[0].select(doc["id"]).run()
    assert next(b for b in app.button if b.label == "Delete permanently").disabled
    app.checkbox[0].check().run()
    click(app, "Delete permanently")
    assert server.get("documents/" + doc["id"]).status_code == 404
    assert len(server.get("documents").json()) == len(library)


def test_rejected_file_alert_and_dashboard_refresh(library, server):
    app = start()
    goto(app, 1)
    app.file_uploader[0].set_value(
        [("[sample](example).pdf", b"not a PDF", "application/pdf")]
    ).run()
    next(b for b in app.button if b.label == "Upload and index").click().run()
    assert not app.exception and len(app.error) == 1
    assert r"\[sample\]\(example\)" in app.error[0].value
    assert "signature" in app.error[0].value.lower()
    goto(app, 0)
    before = server.get("workspace/overview").json()["counts"]
    assert before["documents"] == len(library)
    added = (
        server.post(
            "documents",
            files={"file": ("Additional.pdf", pdf("A new observation."), "application/pdf")},
        )
        .raise_for_status()
        .json()
    )
    try:
        page = click(app, "Refresh")
        assert "Additional.pdf" in page
        counts = server.get("workspace/overview").json()["counts"]
        assert counts["documents"] == before["documents"] + 1
        for label, key in [
            ("Documents", "documents"),
            ("Processed", "processed"),
            ("Indexed chunks", "chunks"),
            ("Questions asked", "questions"),
        ]:
            assert f"{label}</div><strong>{counts[key]}</strong>" in page
    finally:
        server.delete("documents/" + added["id"]).raise_for_status()
    assert "Additional.pdf" not in click(app, "Refresh")
