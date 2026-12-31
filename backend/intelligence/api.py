"""Synchronous local analysis routes that reuse the library's CPU lock."""

import logging
from contextlib import contextmanager
from time import perf_counter
from uuid import UUID

from fastapi import APIRouter, Query

from backend.api import Store
from backend.evaluation.metrics import Evaluation, evaluate
from backend.intelligence.comparison import compare
from backend.intelligence.extraction import extract
from backend.intelligence.research import research
from backend.intelligence.schemas import CompareRequest, ResearchRequest, SummaryRequest
from backend.intelligence.summary import summarize

router = APIRouter(prefix="/api/v1", tags=["document intelligence"])
log = logging.getLogger("backend")


@contextmanager
def operation(store, name):
    with store.lock:
        store.sync()
        start = perf_counter()
        yield
        log.info("Completed %s in %.1f ms", name, (perf_counter() - start) * 1000)


@router.post("/documents/{document_id}/summary")
def summary(document_id: UUID, options: SummaryRequest, store: Store):
    """Build a cited full, section, executive or key-point summary."""
    with operation(store, "summary"):
        return summarize(store, str(document_id), options)


@router.get("/documents/{document_id}/information")
def information(document_id: UUID, store: Store, limit: int = Query(default=50, ge=1, le=250)):
    """Extract structured date, measurement, definition and name candidates."""
    with operation(store, "extraction"):
        return extract(store, str(document_id), limit)


@router.post("/compare")
def comparison(request: CompareRequest, store: Store):
    """Compare every pair of selected PDFs and flag possible conflicts."""
    with operation(store, "comparison"):
        return compare(store, [str(uid) for uid in request.document_ids], request.max_results)


@router.post("/research")
def assistant(request: ResearchRequest, store: Store):
    """Answer a research question with cited notes, a report and gaps in evidence."""
    with operation(store, "research"):
        return research(store, request)


@router.post("/evaluations")
def evaluation(request: Evaluation, store: Store):
    """Score labelled questions against this library without adding chat history."""
    # Each call to ask acquires the same library lock independently.
    result = evaluate(store, request)
    log.info("Evaluated %d labelled questions", len(request.cases))
    return result
