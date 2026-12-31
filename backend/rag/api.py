from uuid import UUID

from fastapi import APIRouter, Response

from backend.api import Limit, Offset, Store
from backend.rag import history
from backend.rag.pipeline import ask
from backend.rag.schemas import Conversation, Question, Turn

router = APIRouter(prefix="/api/v1", tags=["document chat"])


@router.post("/chat")
def chat(request: Question, store: Store) -> Turn:
    """Ask a document question or continue a conversation using its returned ID."""
    return ask(store, request)


@router.get("/conversations")
def conversations(store: Store, limit: Limit = 20, offset: Offset = 0) -> list[Conversation]:
    with store.db.connect() as db:
        return history.list_threads(db, limit, offset)


@router.get("/conversations/{conversation_id}")
def turns(conversation_id: UUID, store: Store, limit: Limit = 20, offset: Offset = 0) -> list[Turn]:
    """Return the latest window in chronological order. Offset counts from newest."""
    with store.db.connect() as db:
        history.scope(db, str(conversation_id))
        return history.recent(db, str(conversation_id), limit, offset)[::-1]


@router.delete("/conversations/{conversation_id}", status_code=204)
def forget(conversation_id: UUID, store: Store) -> Response:
    with store.lock, store.db.connect() as db:
        if not db.execute("DELETE FROM conversations WHERE id=?", (str(conversation_id),)).rowcount:
            raise history.missing()
    return Response(status_code=204)
