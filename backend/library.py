"""Coordinate SQLite and the local index with one CPU-intensive operation at a time."""

import hashlib
import logging
from contextlib import contextmanager
from datetime import UTC, datetime
from threading import Lock
from uuid import uuid4

from backend.config import Settings
from backend.errors import Problem, missing
from backend.ingestion.pdf import extract, validate_upload
from backend.ingestion.text import Chunker
from backend.schemas import Document, Search
from backend.search import SearchIndex
from backend.storage import Database

log = logging.getLogger("backend")


class Library:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.lock = Lock()
        self.db = Database(cfg.data_dir / "database/documents.sqlite3")
        self.chunker = Chunker(cfg)
        self.index = SearchIndex(cfg)
        self.dirty = True
        try:
            self.sync()
        except Exception:
            self.close()
            raise

    def close(self):
        self.index.client.close()

    def sync(self):
        if self.dirty:
            with self.db.connect() as db:
                self.index.reconcile(db)
            self.dirty = False

    @contextmanager
    def write(self):
        """SQLite commits last. Repair the derived index after any rollback."""
        self.dirty = True
        try:
            with self.db.connect() as db:
                yield db
        except Exception:
            try:
                self.sync()
            except Exception as exc:
                log.error("Index repair deferred until next operation type=%s", type(exc).__name__)
            raise
        self.dirty = False

    def upload(self, file):
        with self.lock:
            cfg = self.cfg
            name = file.filename or ""
            data = validate_upload(name, file.content_type or "", file.file, cfg.max_upload_bytes)
            digest = hashlib.sha256(data).hexdigest()
            self.sync()
            with self.db.connect() as db:
                if db.execute("SELECT 1 FROM documents WHERE sha256=?", (digest,)).fetchone():
                    raise Problem(409, "duplicate", "This PDF is already in the library.")
            pdf = extract(data, cfg)
            chunks = []
            for page in pdf.pages:
                for chunk in self.chunker.split(page.text, page.number):
                    if len(chunks) >= cfg.max_chunks:
                        raise Problem(413, "chunk_limit", "The PDF exceeds the chunk limit.")
                    chunks.append(chunk)
            if not chunks:
                raise Problem(422, "no_text", "No indexable text found.")
            doc = Document(
                id=uuid4(),
                filename=name,
                title=(pdf.metadata.get("title") or "").strip() or name,
                sha256=digest,
                size_bytes=len(data),
                created_at=datetime.now(UTC),
                page_count=len(pdf.pages),
                chunk_count=len(chunks),
                chunk_tokens=cfg.chunk_tokens,
                overlap_tokens=cfg.overlap_tokens,
                metadata=pdf.metadata,
            )
            uid = str(doc.id)
            with self.write() as db:
                self.db.insert(db, doc, data, pdf.pages, chunks)
                # Do not expose a partially indexed upload to readers.
                self.index.add(db.execute("SELECT * FROM chunks WHERE document_id=?", (uid,)))
            log.info("Indexed document %s pages=%d chunks=%d", uid, doc.page_count, doc.chunk_count)
            return doc

    def delete(self, uid):
        with self.lock:
            self.sync()
            with self.write() as db:
                if not db.execute("DELETE FROM documents WHERE id=?", (uid,)).rowcount:
                    raise missing()
                self.index.collection.delete(where={"document_id": uid})
            log.info("Deleted document %s", uid)

    def search(self, request: Search):
        with self.lock:
            self.sync()
            uid = str(request.document_id) if request.document_id else None
            if uid:
                self.db.get(uid)
            with self.db.connect() as db:
                return self.index.query(db, request.query, request.top_k, uid)
