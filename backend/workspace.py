"""Read-only views for activity, local model status and saved retrieval ranks."""

import json
from typing import Annotated

import httpx
from fastapi import APIRouter, Query

from backend.api import Store

router = APIRouter(prefix="/api/v1/workspace", tags=["workspace"])


@router.get("/overview")
def overview(store: Store):
    with store.db.connect() as db:
        counts = dict(
            db.execute("""
            SELECT count(*) AS documents, count(*) FILTER (WHERE chunk_count>0) AS processed,
                   coalesce(sum(chunk_count),0) AS chunks, (SELECT count(*) FROM turns) AS questions
            FROM documents
        """).fetchone()
        )
        activity = [
            dict(r)
            for r in db.execute("""
            SELECT * FROM (
                SELECT 'upload' AS kind,filename AS label,created_at,id FROM documents
                UNION ALL
                SELECT 'chat',json_extract(payload,'$.question'),
                       json_extract(payload,'$.created_at'),conversation_id FROM turns
            ) ORDER BY created_at DESC LIMIT 6
        """)
        ]
    cfg = store.cfg.ollama
    try:
        response = httpx.get(cfg.base_url + "/api/tags", timeout=2, trust_env=False)
        models = response.raise_for_status().json()["models"]
        status = "Installed" if any(m["name"] == cfg.model for m in models) else "Missing"
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        status = "Unavailable"
    return {"counts": counts, "activity": activity, "model": cfg.model, "ollama": status}


@router.get("/chunks")
def ranked_chunks(store: Store, ids: Annotated[list[str], Query(min_length=1, max_length=10)]):
    """Fetch exact saved chunks in rank order, omitting deleted documents."""
    with store.db.connect() as db:
        rows = db.execute(
            "SELECT c.*, d.filename FROM chunks c JOIN documents d ON d.id=c.document_id "
            "WHERE c.id IN (SELECT value FROM json_each(?))",
            (json.dumps(ids),),
        )
        found = {r["id"]: dict(r) for r in rows}
    return [found[key] | {"rank": i} for i, key in enumerate(ids, 1) if key in found]
