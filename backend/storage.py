import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from backend.errors import Problem, missing
from backend.schemas import Document

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, filename TEXT NOT NULL, title TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE, size_bytes INTEGER NOT NULL, created_at TEXT NOT NULL,
    page_count INTEGER NOT NULL, chunk_count INTEGER NOT NULL,
    chunk_tokens INTEGER NOT NULL, overlap_tokens INTEGER NOT NULL, metadata TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS originals (
    document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    pdf BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS pages (
    document_id TEXT REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL CHECK (page_number > 0),
    raw_text TEXT NOT NULL, text TEXT NOT NULL,
    PRIMARY KEY(document_id, page_number)
);
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY, document_id TEXT NOT NULL, chunk_number INTEGER NOT NULL,
    page_number INTEGER NOT NULL, start_char INTEGER NOT NULL, end_char INTEGER NOT NULL,
    token_count INTEGER NOT NULL, text TEXT NOT NULL,
    UNIQUE(document_id, chunk_number),
    FOREIGN KEY(document_id, page_number) REFERENCES pages ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS page_chunks ON chunks(document_id, page_number, chunk_number);
CREATE INDEX IF NOT EXISTS newest ON documents(created_at DESC, id);
"""


def document(row: sqlite3.Row | None) -> Document:
    if not row:
        raise missing()
    return Document.model_validate(dict(row) | {"metadata": json.loads(row["metadata"])})


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA temp_store=MEMORY")
            with db:
                yield db

    def get(self, uid: str):
        with self.connect() as db:
            return document(db.execute("SELECT * FROM documents WHERE id=?", (uid,)).fetchone())

    def list_documents(self, limit: int, offset: int):
        with self.connect() as db:
            return [
                document(row)
                for row in db.execute(
                    "SELECT * FROM documents ORDER BY created_at DESC, id LIMIT ? OFFSET ?",
                    (limit, offset),
                )
            ]

    def rename(self, uid: str, title: str):
        with self.connect() as db:
            row = db.execute(
                "UPDATE documents SET title=? WHERE id=? RETURNING *", (title, uid)
            ).fetchone()
            return document(row)

    def original(self, uid: str):
        with self.connect() as db:
            row = db.execute(
                "SELECT filename,pdf FROM originals JOIN documents ON id=document_id "
                "WHERE document_id=?",
                (uid,),
            ).fetchone()
            if not row:
                raise missing()
            return row["filename"], row["pdf"]

    def page(self, uid: str, number: int):
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM pages WHERE document_id=? AND page_number=?", (uid, number)
            ).fetchone()
            if not row:
                raise Problem(404, "page_not_found", "Document or page not found.")
            return dict(row)

    def chunks(self, uid: str, page: int | None, limit: int, offset: int):
        doc = self.get(uid)
        if page and page > doc.page_count:
            raise Problem(404, "page_not_found", "Page not found.")
        with self.connect() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM chunks WHERE document_id=? AND (? IS NULL OR page_number=?) "
                    "ORDER BY chunk_number LIMIT ? OFFSET ?",
                    (uid, page, page, limit, offset),
                )
            ]

    @staticmethod
    def insert(db, doc, contents, pages, chunks):
        fields = doc.model_dump(mode="json")
        fields["metadata"] = json.dumps(fields["metadata"])
        uid = fields["id"]
        db.execute(
            """INSERT INTO documents
          (id,filename,title,sha256,size_bytes,created_at,page_count,chunk_count,
           chunk_tokens,overlap_tokens,metadata)
          VALUES (:id,:filename,:title,:sha256,:size_bytes,:created_at,:page_count,
                  :chunk_count,:chunk_tokens,:overlap_tokens,:metadata)""",
            fields,
        )
        db.execute("INSERT INTO originals VALUES (?,?)", (uid, contents))
        db.executemany(
            "INSERT INTO pages VALUES (?,?,?,?)",
            ((uid, p.number, p.raw_text, p.text) for p in pages),
        )
        db.executemany(
            "INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?)",
            (
                (
                    f"{uid}:{n}",
                    uid,
                    n,
                    c.page_number,
                    c.start_char,
                    c.end_char,
                    c.token_count,
                    c.text,
                )
                for n, c in enumerate(chunks, 1)
            ),
        )
