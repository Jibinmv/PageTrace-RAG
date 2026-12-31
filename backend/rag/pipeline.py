"""One local request at a time keeps sources stable and bounds model memory."""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import perf_counter
from uuid import uuid4

from backend.errors import Problem
from backend.rag import history, ollama, retrieval
from backend.rag.schemas import Citation, Question, Timings, Turn

log = logging.getLogger("backend")
NO_EVIDENCE = "I couldn't find enough evidence in the selected documents to answer that question."


@dataclass
class Trace:
    """Optional observation of the exact retrieval and evidence sent to generation."""

    hits: list[dict] = field(default_factory=list)
    context: list[Citation] = field(default_factory=list)


def ask(store, request: Question, *, trace: Trace | None = None, persist: bool = True) -> Turn:
    start = perf_counter()
    cfg = store.cfg
    top_k = request.top_k or cfg.rag.top_k
    cid = request.conversation_id or uuid4()
    uid = str(request.document_id) if request.document_id else None
    with store.lock:
        store.sync()
        with store.db.connect() as db:
            previous = []
            if request.conversation_id:
                saved = history.scope(db, str(cid))
                if uid and uid != saved:
                    raise Problem(
                        409, "scope_changed", "Start a new conversation for a different scope."
                    )
                uid = saved
                previous = history.recent(db, str(cid), cfg.rag.history_turns)
            if uid:
                store.db.get(uid)
            query = retrieval.resolve(request.question, uid, previous)
            retrieval_start = perf_counter()
            hits = retrieval.retrieve(store, db, query, top_k)
            sources = retrieval.select(store, db, query, hits)
            if trace is not None:
                trace.hits = hits
                trace.context = sources
            retrieved = perf_counter()
            citations = []
            answer = NO_EVIDENCE
            if sources:
                # Normalize line wrapping for generation, retain original offsets in citations.
                choices = {}
                for source in sources:
                    choices.setdefault(" ".join(source.quote.split()), source)
                text = ollama.generate(cfg.ollama, query.search, list(choices))
                source = choices.get(text)
                if source and text != ollama.DECLINE:
                    citations = [source]
                    answer = f"{text} [{source.filename}, p. {source.page_number}]"
                elif text != ollama.DECLINE:
                    log.warning("Rejected unsupported model output")
            generated = perf_counter()
            timing = Timings(
                top_k=top_k,
                retrieved=len(hits),
                evidence_count=len(sources),
                retrieval_ms=round((retrieved - retrieval_start) * 1000, 2),
                generation_ms=round((generated - retrieved) * 1000, 2) if sources else 0,
                total_ms=round((generated - start) * 1000, 2),
            )
            turn = Turn(
                conversation_id=cid,
                created_at=datetime.now(UTC),
                question=request.question,
                answer=answer,
                grounded=bool(citations),
                citations=citations,
                metrics=timing,
                retrieved_chunk_ids=[hit["id"] for hit in hits],
            )
            if persist:
                history.save(db, turn, uid, request.conversation_id is None)
        log.info(
            "Chat grounded=%s retrieved=%d evidence=%d retrieval_ms=%.2f generation_ms=%.2f",
            turn.grounded,
            len(hits),
            len(sources),
            timing.retrieval_ms,
            timing.generation_ms,
        )
        return turn
