from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from backend.errors import Problem
from backend.library import Library
from backend.schemas import Document, Hit, PageText, Passage, Rename, Search

router = APIRouter(prefix="/api/v1")


def library(request: Request) -> Library:
    return request.app.state.library


Store = Annotated[Library, Depends(library)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=2**31 - 1)]


@router.post("/documents", status_code=201, tags=["documents"])
async def upload(request: Request, file: UploadFile, store: Store, response: Response) -> Document:
    """Import one PDF and finish indexing before returning its metadata."""
    if len((await request.form()).multi_items()) != 1:
        raise Problem(400, "single_file", "Send exactly one file in the file field.")
    doc = await run_in_threadpool(store.upload, file)
    response.headers["Location"] = f"/api/v1/documents/{doc.id}"
    return doc


@router.get("/documents", tags=["documents"])
def documents(store: Store, limit: Limit = 20, offset: Offset = 0) -> list[Document]:
    return store.db.list_documents(limit, offset)


@router.get("/documents/{document_id}", tags=["documents"])
def details(document_id: UUID, store: Store) -> Document:
    return store.db.get(str(document_id))


@router.patch("/documents/{document_id}", tags=["documents"])
def rename(document_id: UUID, change: Rename, store: Store) -> Document:
    """Change the display title while preserving original PDF metadata."""
    return store.db.rename(str(document_id), change.title)


@router.get(
    "/documents/{document_id}/file",
    tags=["documents"],
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def download(document_id: UUID, store: Store) -> Response:
    name, data = store.db.original(str(document_id))
    return Response(
        data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/documents/{document_id}/pages/{page_number}", tags=["documents"])
def page_text(
    document_id: UUID, page_number: Annotated[int, Path(ge=1, le=2**31 - 1)], store: Store
) -> PageText:
    return store.db.page(str(document_id), page_number)


@router.get("/documents/{document_id}/chunks", tags=["documents"])
def chunks(
    document_id: UUID,
    store: Store,
    page: Annotated[int | None, Query(ge=1)] = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[Passage]:
    return store.db.chunks(str(document_id), page, limit, offset)


@router.delete("/documents/{document_id}", status_code=204, tags=["documents"])
def delete(document_id: UUID, store: Store) -> Response:
    store.delete(str(document_id))
    return Response(status_code=204)


@router.post("/search", tags=["search"])
def search(body: Search, store: Store) -> list[Hit]:
    """Return nearest passages by cosine similarity, optionally within a document."""
    return store.search(body)
