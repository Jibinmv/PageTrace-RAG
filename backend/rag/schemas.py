from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=500)
    conversation_id: UUID | None = None
    document_id: UUID | None = None
    top_k: int | None = Field(default=None, ge=1, le=10)


class Citation(BaseModel):
    document_id: UUID
    filename: str
    page_number: int
    chunk_id: str
    start_char: int
    end_char: int
    quote: str


class Timings(BaseModel):
    retrieval_ms: float
    generation_ms: float
    total_ms: float
    top_k: int
    retrieved: int
    evidence_count: int


class Turn(BaseModel):
    conversation_id: UUID
    created_at: datetime
    question: str
    answer: str
    grounded: bool
    citations: list[Citation]
    metrics: Timings
    # Older saved conversations predate retrieval inspection.
    retrieved_chunk_ids: list[str] = Field(default_factory=list)


class Conversation(BaseModel):
    id: UUID
    document_id: UUID | None
    created_at: datetime
    turns: int
