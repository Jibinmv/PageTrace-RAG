from io import BytesIO

import numpy as np
import pytest
from pydantic import ValidationError

from backend.config import ROOT, settings
from backend.embeddings import MiniLM
from backend.errors import Problem
from backend.ingestion.pdf import extract, validate_upload
from backend.ingestion.text import Chunker, clean_text


def test_text_cleaning():
    raw = "  cafe\u0301\t\t42\r\n\r\n\n\nTerms\u00ad  \x00and\u00a0conditions \ufeff "
    assert clean_text(raw) == "café 42\n\nTerms and conditions"
    assert clean_text("a-b\nc") == "a-b\nc"


def test_no_truncation_and_precise_offsets():
    cfg = settings()
    chunker = Chunker(cfg)
    text = "cat " * 409 + "last"
    chunks = list(chunker.split(text, 7))
    assert [c.token_count for c in chunks] == [200, 200, 70]
    assert chunks[-1].text.endswith("last")
    for c in chunks:
        assert c.page_number == 7
        assert text[c.start_char : c.end_char] == c.text
    assert len(text[chunks[1].start_char : chunks[0].end_char].split()) == 30
    assert list(chunker.split("", 1)) == []


def test_configurable_exact_boundary():
    splitter = Chunker(settings(chunk_tokens=3, overlap_tokens=0))
    assert [c.text for c in splitter.split("red green blue one two three", 1)] == [
        "red green blue",
        "one two three",
    ]


@pytest.mark.parametrize(
    "overrides",
    [
        {"chunk_tokens": 10, "overlap_tokens": 10},
        {"overlap_tokens": -1},
        {"chunk_tokens": 255},
        {"data_dir": ROOT.parent},
        {"max_pages": 0},
    ],
)
def test_invalid_settings(overrides):
    with pytest.raises(ValidationError):
        settings(**overrides)


def test_page_boundaries_and_original_metadata(cfg, make_pdf):
    result = extract(make_pdf("First sheet", "", "Last sheet"), cfg)
    assert result.metadata["author"] == "A. Researcher"
    assert [(p.number, p.text) for p in result.pages] == [
        (1, "First sheet"),
        (2, ""),
        (3, "Last sheet"),
    ]


@pytest.mark.parametrize(
    ("limits", "code"),
    [
        ({"max_pages": 1}, "page_limit"),
        ({"max_text_chars": 8}, "text_limit"),
        ({"max_page_chars": 3}, "text_limit"),
    ],
)
def test_pdf_resource_limits(make_pdf, limits, code):
    with pytest.raises(Problem) as exc:
        extract(make_pdf("Hello", "There"), settings(**limits))
    assert (exc.value.status, exc.value.code) == (413, code)


def test_exact_byte_limit(make_pdf):
    data = make_pdf("test")
    assert validate_upload("x.PDF", "application/octet-stream", BytesIO(data), len(data)) == data
    with pytest.raises(Problem) as exc:
        validate_upload("x.pdf", "application/pdf", BytesIO(data), len(data) - 1)
    assert exc.value.status == 413


def test_normalized_onnx_embeddings(cfg):
    model = MiniLM(cfg)
    vectors = model.encode(["A puppy is running", "A dog at play", "Stock market prices"])
    assert vectors.shape == (3, 384)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0)
    assert vectors[0] @ vectors[1] > vectors[0] @ vectors[2]
    with pytest.raises(Problem, match="256-token"):
        model.encode(["cat " * 255])
