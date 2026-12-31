from time import perf_counter
from uuid import uuid4

import pytest

from backend.intelligence.comparison import classify
from backend.intelligence.research import numeric_gap


@pytest.mark.ollama
@pytest.mark.parametrize("mode", ["full", "sections", "executive", "key_points"])
def test_summary_modes(library, mode):
    client, ids, verify = library
    start = perf_counter()
    result = client.post(
        f"/api/v1/documents/{ids[0]}/summary", json={"mode": mode, "max_points": 4}
    )
    data = result.raise_for_status().json()
    print(
        f"{mode}: {perf_counter() - start:.2f}s, {len(data['points'])} points, highlight={bool(data['model_highlight'])}"
    )
    assert data["mode"] == mode and data["pages_read"] == 3
    assert data["sections_read"] == 3 and 1 <= len(data["points"]) <= 4
    for source in data["points"]:
        verify(source)
    if data["model_highlight"]:
        verify(data["model_highlight"])
    if mode == "full":
        assert {s["page_number"] for s in data["points"]} == {1, 2, 3}
    if mode == "executive":
        assert len(data["points"]) <= 3
        assert any("percent" in s["quote"] or "recommends" in s["quote"] for s in data["points"])
    if mode == "sections":
        assert [s["section"] for s in data["sections"]] == ["Overview", "Methods", "Results"]
        for section in data["sections"]:
            assert section["summary"]
            for point in section["points"]:
                verify(point)
    if mode == "key_points":
        assert data["summary"].startswith("- ")
    assert "[Baseline.pdf, p." in data["summary"]


@pytest.mark.parametrize("count", [2, 3])
def test_comparison(library, count):
    client, ids, verify = library
    r = client.post("/api/v1/compare", json={"document_ids": ids[:count], "max_results": 12})
    report = r.raise_for_status().json()
    assert len(report["pairs"]) == count * (count - 1) // 2
    pair = report["pairs"][0]
    assert any("smart meters" in x["sources"][0]["quote"] for x in pair["similarities"])
    assert pair["differences"]
    assert any("Energy use" in x["sources"][0]["quote"] for x in pair["conflicts"])
    for pair in report["pairs"]:
        for kind in ("similarities", "differences", "conflicts"):
            for finding in pair[kind]:
                for source in finding["sources"]:
                    verify(source)


def test_information(library):
    client, ids, verify = library
    result = client.get(f"/api/v1/documents/{ids[0]}/information").raise_for_status().json()
    for group, value in [
        ("dates", "12 March 2023"),
        ("statistics", "18 percent"),
        ("names", "Mira Patel"),
        ("entities", "Arbor Institute"),
        ("definitions", "Load shifting"),
    ]:
        assert value in [i["value"] for i in result[group]], result[group]
        for item in result[group]:
            verify(item["source"])
    assert result["names"][0]["kind"] == "person"
    assert "moving demand" in result["definitions"][0]["meaning"]
    assert not {"12", "2023"}.intersection(r["value"] for r in result["statistics"])
    limited = client.get(f"/api/v1/documents/{ids[0]}/information?limit=1").json()
    assert limited["counts"]["statistics"] >= 3 and len(limited["statistics"]) == 1


@pytest.mark.ollama
def test_complex_research_notes_report(library):
    client, ids, verify = library
    start = perf_counter()
    response = client.post(
        "/api/v1/research",
        json={
            "question": "How much did energy use decrease? How much did heating costs fall?",
            "document_ids": ids[:2],
        },
    )
    data = response.raise_for_status().json()
    print(f"Research: {perf_counter() - start:.2f}s, highlight={bool(data['model_highlight'])}")
    print(data["report_markdown"])
    assert data["grounded"] and len(data["notes"]) == 2
    assert "6 percentage points" in data["answer"]
    assert "Agreement" in data["report_markdown"]
    for note in data["notes"]:
        assert {f["document_id"] for f in note["findings"]} == set(ids[:2])
    for f in data["findings"]:
        verify(f)
        assert f"[{f['filename']}, p. {f['page_number']}]" in data["report_markdown"]
    if data["model_highlight"]:
        verify(data["model_highlight"])
    assert client.get("/api/v1/conversations").json() == []


def test_research_without_evidence(library):
    client, ids, _ = library
    r = client.post(
        "/api/v1/research", json={"question": "Who discovered Saturn?", "document_ids": ids}
    )
    data = r.raise_for_status().json()
    assert not data["grounded"] and not data["findings"]
    assert data["notes"][0]["missing_documents"] == ids


def test_scope_and_validation(library):
    client, ids, _ = library
    for invalid in [ids[:1], [ids[0], ids[0]]]:
        assert client.post("/api/v1/compare", json={"document_ids": invalid}).status_code == 422
    assert (
        client.post("/api/v1/compare", json={"document_ids": [str(uuid4()), ids[0]]}).status_code
        == 404
    )
    assert (
        client.post(f"/api/v1/documents/{ids[0]}/summary", json={"mode": "invalid"}).status_code
        == 422
    )
    assert (
        client.post("/api/v1/research", json={"question": "test", "document_ids": []}).status_code
        == 422
    )


@pytest.mark.parametrize(
    ("a", "b", "label"),
    [
        ("Access is permitted.", "Access is not permitted.", "conflicts"),
        ("The trial started in 2022.", "The trial started in 2024.", "conflicts"),
        ("Revenue was 20 dollars in 2022.", "Revenue was 30 dollars in 2023.", "differences"),
        ("Length was 30 km.", "Length was 30 meters.", "differences"),
        ("Revenue rose by 8 percent.", "Revenue rose by 8 percent.", "similarities"),
    ],
)
def test_conflict_rules(a, b, label):
    assert classify(a, b, 0.96)[0] == label
    assert numeric_gap(a, b) in {None, "0 percentage points"}
