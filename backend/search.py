"""Chroma stores vectors and keys. SQLite owns the passage text and metadata."""

import logging
from itertools import batched

import chromadb

from backend.config import Settings
from backend.embeddings import MiniLM
from backend.errors import Problem

log = logging.getLogger("backend")


class SearchIndex:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.encoder = None
        self.client = chromadb.PersistentClient(
            path=str(cfg.data_dir / "chroma"),
            settings=chromadb.Settings(anonymized_telemetry=False),
        )
        try:
            self.collection = self.client.get_or_create_collection(
                "minilm_l6_v2_384",
                embedding_function=None,
                configuration={"hnsw": {"space": "cosine", "num_threads": 1}},
            )
        except Exception:
            self.client.close()
            raise

    def encode(self, texts):
        if self.encoder is None:
            self.encoder = MiniLM(self.cfg)
        return self.encoder.encode(texts)

    def add(self, rows):
        for batch in batched(rows, self.cfg.batch_size):
            self.collection.upsert(
                ids=[r["id"] for r in batch],
                embeddings=self.encode([r["text"] for r in batch]),
                metadatas=[
                    {"document_id": r["document_id"], "page_number": r["page_number"]}
                    for r in batch
                ],
            )

    def reconcile(self, db):
        # An interrupted write can leave one store ahead of the other.
        indexed = set(self.collection.get(include=[])["ids"])
        missing = []
        for row in db.execute("SELECT id FROM chunks"):
            if row["id"] in indexed:
                indexed.remove(row["id"])
            else:
                missing.append(row["id"])
        if indexed or missing:
            log.warning("Reconciling index: %d stale, %d missing", len(indexed), len(missing))
            for ids in batched(indexed, 500):
                self.collection.delete(ids=list(ids))
            self.add(
                db.execute("SELECT * FROM chunks WHERE id=?", (key,)).fetchone() for key in missing
            )

    def query(self, db, question, top_k, uid, vector=None):
        if vector is None and not self.collection.count():
            return []
        results = self.collection.query(
            query_embeddings=vector if vector is not None else self.encode([question]),
            n_results=top_k,
            where={"document_id": uid} if uid else None,
            include=["distances"],
        )
        hits = []
        for key, distance in zip(results["ids"][0], results["distances"][0], strict=True):
            row = db.execute(
                "SELECT chunks.*,filename,title FROM chunks JOIN documents "
                "ON documents.id=chunks.document_id WHERE chunks.id=?",
                (key,),
            ).fetchone()
            if row is None or (uid and row["document_id"] != uid):
                raise Problem(503, "index_mismatch", "The search index needs synchronization.")
            hits.append(dict(row) | {"score": max(-1.0, min(1.0, 1.0 - distance))})
        return hits
