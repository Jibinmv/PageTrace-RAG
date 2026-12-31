"""Extractive summaries with semantic coverage and a constrained local lead sentence."""

from backend.errors import Problem
from backend.intelligence.evidence import rank, sections
from backend.rag import ollama
from backend.rag.controls import looks_like_instruction


def choose_lead(store, question, candidates):
    """Ollama can highlight one verified sentence. No uncited generated prose is accepted."""
    choices = {}
    budget = store.cfg.rag.context_bytes
    for fact in candidates:
        size = len(fact.text.encode()) + 8
        if size <= budget:
            choices.setdefault(fact.text, fact)
            budget -= size
        if len(choices) == 6:
            break
    if not choices or looks_like_instruction(question):
        return None
    answer = ollama.generate(store.cfg.ollama, question, list(choices))
    return choices.get(answer)


def summarize(store, uid, request):
    groups = sections(store, uid)
    if not groups:
        raise Problem(422, "no_summary", "No usable text was found for a summary.")
    mode = request.mode
    limit = request.max_points
    selected = []
    by_section = []
    if mode == "sections":
        for group in groups:
            points = rank(store, group.facts, min(limit, 3))
            points.sort(key=lambda s: (s.page_number, s.start_char))
            by_section.append(
                {
                    "section": group.heading,
                    "points": points,
                    "summary": " ".join(s.cited for s in points),
                }
            )
        candidates = [item["points"][0] for item in by_section]
        selected = rank(store, candidates, limit)
    elif mode == "full":
        # Cover each section before adding secondary points. The final ordering
        # follows the PDF even if a section's most central sentence comes last.
        lists = [rank(store, g.facts, min(limit, 3)) for g in groups]
        primary = [items[0] for items in lists]
        if len(primary) > limit:
            selected = rank(store, primary, limit)
        else:
            selected = primary
            for offset in (1, 2):
                selected.extend(items[offset] for items in lists if len(items) > offset)
            selected = selected[:limit]
        selected.sort(key=lambda s: (s.page_number, s.start_char))
    else:
        facts = [fact for group in groups for fact in group.facts]
        selected = rank(store, facts, min(limit, 3) if mode == "executive" else limit, mode)
    focus = {
        "full": "Which sentence best summarizes the main subject of the document?",
        "sections": "What is the main finding across these sections?",
        "executive": "What is the most important outcome or decision for a manager?",
        "key_points": "What is the most important measurable finding?",
    }[mode]
    highlight = choose_lead(store, focus, selected)
    if highlight and mode in {"executive", "key_points"}:
        selected.remove(highlight)
        selected.insert(0, highlight)
    if mode == "sections":
        text = "\n\n".join(f"{part['section']}\n{part['summary']}" for part in by_section)
    elif mode == "key_points":
        text = "\n".join("- " + f.cited for f in selected)
    else:
        text = " ".join(f.cited for f in selected)
    return {
        "document_id": uid,
        "mode": mode,
        "summary": text,
        "points": selected,
        "sections": by_section,
        "model_highlight": highlight,
        "sections_read": len(groups),
        "pages_read": store.db.get(uid).page_count,
    }
