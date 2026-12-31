"""Additive schema and conversation persistence using the existing SQLite store."""

from backend.errors import Problem
from backend.rag.schemas import Turn

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
    document_id TEXT REFERENCES documents(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS turns (
    seq INTEGER PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    source_id TEXT REFERENCES documents(id) ON DELETE CASCADE,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS conversation_turns ON turns(conversation_id, seq);
CREATE INDEX IF NOT EXISTS source_turns ON turns(source_id);
"""


def initialize(store):
    with store.connect() as db:
        db.executescript(SCHEMA)
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='passage_fts'").fetchone():
            # One-time backfill for PDFs uploaded before Phase 3.
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE VIRTUAL TABLE passage_fts USING fts5(
                    chunk_id UNINDEXED, text, tokenize='porter unicode61'
                );
                INSERT INTO passage_fts(chunk_id,text) SELECT id,text FROM chunks;
                CREATE TRIGGER passage_add AFTER INSERT ON chunks BEGIN
                    INSERT INTO passage_fts(chunk_id,text) VALUES (new.id,new.text);
                END;
                CREATE TRIGGER passage_remove AFTER DELETE ON chunks BEGIN
                    DELETE FROM passage_fts WHERE chunk_id=old.id;
                END;
                COMMIT;
            """)


def missing():
    return Problem(404, "conversation_not_found", "Conversation not found.")


def scope(db, cid):
    row = db.execute("SELECT document_id FROM conversations WHERE id=?", (cid,)).fetchone()
    if row is None:
        raise missing()
    return row["document_id"]


def recent(db, cid, limit, offset=0):
    rows = db.execute(
        "SELECT payload FROM turns WHERE conversation_id=? ORDER BY seq DESC LIMIT ? OFFSET ?",
        (cid, limit, offset),
    )
    return [Turn.model_validate_json(row[0]) for row in rows]


def save(db, turn: Turn, uid, new):
    cid = str(turn.conversation_id)
    if new:
        db.execute(
            "INSERT INTO conversations(id,created_at,document_id) VALUES (?,?,?)",
            (cid, turn.created_at.isoformat(), uid),
        )
    source = str(turn.citations[0].document_id) if turn.citations else None
    db.execute(
        "INSERT INTO turns(conversation_id,source_id,payload) VALUES (?,?,?)",
        (cid, source, turn.model_dump_json()),
    )


def list_threads(db, limit, offset):
    return [
        dict(r)
        for r in db.execute(
            """
        SELECT c.*, count(t.seq) AS turns FROM conversations c
        LEFT JOIN turns t ON c.id=t.conversation_id GROUP BY c.id
        ORDER BY max(t.seq) DESC, c.id LIMIT ? OFFSET ?
    """,
            (limit, offset),
        )
    ]
