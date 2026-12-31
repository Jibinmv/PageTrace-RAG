"""Each test uses fresh project-local stores, never the real library."""

from uuid import uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient

from backend.config import ROOT, settings
from backend.main import create_app


@pytest.fixture
def cfg():
    directory = ROOT / ".cache/backend-tests" / uuid4().hex
    return settings(
        data_dir=directory / "data", log_dir=directory / "logs", chunk_tokens=32, overlap_tokens=5
    )


@pytest.fixture
def client(cfg):
    with TestClient(create_app(cfg)) as session:
        yield session


@pytest.fixture
def make_pdf():
    def build(*pages, title="Research notes", locked=False):
        with pymupdf.open() as doc:
            doc.set_metadata({"title": title, "author": "A. Researcher", "subject": "Testing"})
            for text in pages:
                page = doc.new_page()
                if text:
                    remaining = page.insert_textbox((40, 40, 550, 790), text, fontsize=10)
                    assert remaining >= 0
            if locked:
                return doc.tobytes(
                    encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="test", owner_pw="owner-test"
                )
            return doc.tobytes()

    return build
