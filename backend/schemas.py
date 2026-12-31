from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Document(BaseModel):
    id: UUID
    filename: str
    title: str
    sha256: str
    size_bytes: int
    created_at: datetime
    page_count: int
    chunk_count: int
    chunk_tokens: int
    overlap_tokens: int
    metadata: dict[str, str | None]


class PageText(BaseModel):
    document_id: UUID
    page_number: int
    raw_text: str
    text: str


class Passage(BaseModel):
    id: str
    document_id: UUID
    chunk_number: int
    page_number: int
    start_char: int
    end_char: int
    token_count: int
    text: str


class Rename(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=255)


class Search(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(min_length=1, max_length=2000)
    document_id: UUID | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class Hit(Passage):
    filename: str
    title: str
    score: float
