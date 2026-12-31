"""Local test library, independent of the user's project data."""

from io import BytesIO
from uuid import uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from backend.config import ROOT, settings
from backend.main import create_app


@pytest.fixture(scope="module")
def library():
    location = ROOT / ".cache/advanced-tests" / uuid4().hex
    cfg = settings(data_dir=location / "data", log_dir=location / "logs")
    pages = {
        "Baseline.pdf": [
            "Overview\nMira Patel led the study at Arbor Institute. The trial began on 12 March 2023. The pilot uses smart meters. The research team used weekly logs.",
            "Methods\nLoad shifting means moving demand to quieter periods. The pilot covered 48 buildings. Staff recorded office temperatures. The records include weather observations.",
            "Results\nEnergy use decreased by 18 percent. Heating costs fell by 7 percent. The study measured carbon emissions. The board recommends extending the pilot.",
        ],
        "Review.pdf": [
            "Overview\nThe pilot uses smart meters. The study was reviewed in Oslo. The data came from a separate survey.",
            "Results\nEnergy use decreased by 24 percent. Heating costs fell by 7 percent. The team recommends new sensors.",
        ],
        "Appendix.pdf": [
            "Guidelines for field work. The pilot uses smart meters. Calibration is required every week."
        ],
    }
    ids = []
    originals = {}
    with TestClient(create_app(cfg)) as client:
        for name, texts in pages.items():
            with pymupdf.open() as pdf:
                for text in texts:
                    assert pdf.new_page().insert_textbox((40, 50, 550, 780), text, fontsize=12) >= 0
                data = pdf.tobytes()
            result = client.post(
                "/api/v1/documents", files={"file": (name, data, "application/pdf")}
            )
            ids.append(result.raise_for_status().json()["id"])
            originals[name] = [p.extract_text() for p in PdfReader(BytesIO(data)).pages]

        def verify(source):
            assert source["document_id"] == ids[list(pages).index(source["filename"])]
            original = originals[source["filename"]][source["page_number"] - 1]
            assert " ".join(source["quote"].split()) in " ".join(original.split())
            text = client.get(
                f"/api/v1/documents/{source['document_id']}/pages/{source['page_number']}"
            ).json()["text"]
            assert text[source["start_char"] : source["end_char"]] == source["quote"]

        yield client, ids, verify
