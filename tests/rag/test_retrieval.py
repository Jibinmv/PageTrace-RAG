"""Small labelled retrieval check using the same hybrid path as chat."""

from statistics import median
from time import perf_counter

from backend.rag.retrieval import resolve, retrieve


def test_retrieval_on_labelled_questions(client, pdf):
    pages = [
        "The glacier team uses radar to measure the thickness of ice.",
        "The clinic gives children vaccinations against measles.",
        "Solar panels turn sunlight into electric power.",
        "Invoices must be paid within thirty days of delivery.",
        "The library loans each reader up to three books at once.",
        "The diagnostics identifier for the pump controller is QZM412.",
        "The pressure gauge must be tested before starting the pump.",
        "Invoices for delivery must include the customer address.",
    ]
    questions = [
        ("How do scientists measure glacier ice?", 1),
        ("Which disease does the clinic immunize kids against?", 2),
        ("What generates electricity from sunshine?", 3),
        ("How soon is payment due for an invoice?", 4),
        ("How many books can a borrower take home?", 5),
        ("QZM412", 6),
        ("What should be checked before starting the pump?", 7),
        ("What address is required on a delivery invoice?", 8),
    ]
    response = client.post(
        "/api/v1/documents", files={"file": ("Manual.pdf", pdf(*pages), "application/pdf")}
    )
    assert response.status_code == 201
    store = client.app.state.library
    times = []
    ranks = []
    with store.lock, store.db.connect() as db:
        for question, expected in questions:
            t = perf_counter()
            hits = retrieve(store, db, resolve(question, None, []), 3)
            times.append((perf_counter() - t) * 1000)
            numbers = [hit["page_number"] for hit in hits]
            ranks.append(numbers.index(expected) + 1 if expected in numbers else 0)
    print(
        f"Hybrid retrieval: ranks {ranks}, top 1 {ranks.count(1)}/{len(ranks)}, "
        f"top 3 {sum(bool(r) for r in ranks)}/{len(ranks)}, median {median(times):.2f} ms"
    )
    assert all(ranks)
    assert ranks.count(1) >= 6
