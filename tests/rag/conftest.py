from uuid import uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient

from backend.config import ROOT, settings
from backend.main import create_app


@pytest.fixture
def cfg():
    root = ROOT / ".cache/rag-tests" / uuid4().hex
    return settings(data_dir=root / "data", log_dir=root / "logs")


@pytest.fixture
def client(cfg):
    with TestClient(create_app(cfg)) as session:
        yield session


@pytest.fixture
def pdf():
    def build(*pages):
        with pymupdf.open() as doc:
            for text in pages:
                page = doc.new_page()
                if text:
                    assert page.insert_textbox((35, 50, 560, 790), text, fontsize=12) >= 0
            return doc.tobytes()

    return build
