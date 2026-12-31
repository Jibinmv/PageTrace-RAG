"""Phase 1 only. No application code or persistent database is needed."""

import importlib
import os
import site
import sqlite3
import sys
import tempfile
from contextlib import closing
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[2]


def test_isolation():
    assert sys.version_info[:3] == (3, 12, 8)
    assert sys.prefix != sys.base_prefix
    assert Path(sys.prefix).resolve() == ROOT / ".venv"
    assert not site.ENABLE_USER_SITE
    assert sys.maxsize > 2**32
    for path in (tempfile.gettempdir(), os.environ["HF_HOME"], os.environ["PIP_CACHE_DIR"]):
        assert Path(path).resolve().is_relative_to(ROOT)
    print(f"Interpreter: {sys.executable} ({sys.version.split()[0]})")


def test_pinned_packages():
    lines = (ROOT / "requirements/windows-py312.lock").read_text(encoding="utf-8").splitlines()
    pins = [Requirement(line) for line in lines if line and not line.startswith("#")]
    assert pins
    for pin in pins:
        dist = metadata.distribution(pin.name)
        assert dist.version in pin.specifier, pin.name
        assert Path(dist.locate_file("")).resolve().is_relative_to(ROOT / ".venv")
    print(f"Verified {len(pins)} locked packages in .venv")


def test_direct_imports(monkeypatch):
    # Keep tools that consult home-directory preferences inside the test workspace.
    home = ROOT / ".cache" / "test-home"
    home.mkdir(exist_ok=True)
    for key in ("HOME", "USERPROFILE", "XDG_CACHE_HOME"):
        monkeypatch.setenv(key, str(home))
    for name in (
        "fastapi",
        "uvicorn",
        "python_multipart",
        "pydantic",
        "pydantic_settings",
        "httpx",
        "pypdf",
        "chromadb",
        "numpy",
        "onnxruntime",
        "tokenizers",
        "psutil",
        "streamlit",
        "plotly",
        "pytest",
    ):
        module = importlib.import_module(name)
        assert Path(module.__file__).resolve().is_relative_to(ROOT / ".venv"), name
        print(f"{name} {metadata.version(name)}")


def test_sqlite_fts5():
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE probe USING fts5(content)")
        db.execute("INSERT INTO probe VALUES ('environment test')")
        row = db.execute("SELECT bm25(probe) FROM probe WHERE probe MATCH 'test'").fetchone()
        assert row and isinstance(row[0], float)
    print(f"SQLite {sqlite3.sqlite_version} with FTS5 and BM25")


def test_chroma_runtime():
    import chromadb

    client = chromadb.EphemeralClient(settings=chromadb.Settings(anonymized_telemetry=False))
    assert client.heartbeat() > 0
    print("Chroma in-memory heartbeat OK")
