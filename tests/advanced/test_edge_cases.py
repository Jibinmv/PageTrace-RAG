import pytest

from backend.intelligence.comparison import classify
from backend.intelligence.evidence import sections, shortlist, spans
from backend.intelligence.extraction import entities
from backend.intelligence.research import numeric_gap, topics
from backend.intelligence.schemas import ResearchRequest
from backend.intelligence.summary import choose_lead
from backend.rag import ollama


def test_unheaded_page_and_abbreviations(library):
    client, ids, _ = library
    groups = sections(client.app.state.library, ids[-1])
    assert groups[0].heading == "Page 1"
    text = "Dr. Ana Costa led the project at Metro University. A report followed."
    first = next(spans(text, 0, len(text), ids[0], "example.pdf", 1))
    assert ("Ana Costa", "person") in list(entities(first.text))
    assert ("Metro University", "organization") in list(entities(first.text))


def test_long_section_covers_both_ends():
    text = " ".join(f"Measurement number {i}." for i in range(500))
    facts = list(spans(text, 0, len(text), "id", "long.pdf", 1))
    selected = shortlist(facts, 128)
    assert len(selected) == 128
    assert facts.index(selected[0]) < 4 and facts.index(selected[-1]) >= 496


def test_unverified_model_highlight_discarded(library, monkeypatch):
    client, ids, _ = library
    store = client.app.state.library
    facts = sections(store, ids[0])[0].facts
    monkeypatch.setattr(ollama, "generate", lambda *args: "Unsupported content")
    assert choose_lead(store, "What happened?", facts) is None


def test_explicit_research_aspects(library):
    _, ids, _ = library
    aspects = ["Heating costs", "Energy use"]
    assert topics(ResearchRequest(question="Compare", aspects=aspects, document_ids=ids)) == aspects


@pytest.mark.parametrize(
    ("one", "two", "expected"),
    [
        ("Sales rose by 10 percent.", "Sales fell by 10 percent.", "conflicts"),
        ("The office is in Lisbon.", "The office is in Madrid.", "differences"),
        ("The target was 1,000 units.", "The target was 1000 units.", "similarities"),
        ("Energy use decreased by 18 percent.", "Energy use decreased by 24 percent.", "conflicts"),
    ],
)
def test_claim_alignment(one, two, expected):
    assert classify(one, two, 0.94)[0] == expected


def test_numeric_gap_respects_units():
    assert (
        numeric_gap("Output fell by 5.5 percent.", "Output fell by 8 percent.")
        == "2.5 percentage points"
    )
    assert numeric_gap("Output fell by 5 percent.", "Output fell by 8 tons.") is None
    assert numeric_gap("Output fell by 5 tons in 2021.", "Output fell by 8 tons in 2022.") is None
