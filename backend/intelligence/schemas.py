from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SummaryRequest(Options):
    mode: Literal["full", "sections", "executive", "key_points"] = "full"
    max_points: int = Field(default=6, ge=1, le=15)


class Documents(Options):
    document_ids: list[UUID] = Field(min_length=2, max_length=8)

    @field_validator("document_ids")
    @classmethod
    def distinct(cls, ids):
        if len(set(ids)) != len(ids):
            raise ValueError("Choose different documents.")
        return ids


class CompareRequest(Documents):
    max_results: int = Field(default=5, ge=1, le=12)


class ResearchRequest(Options):
    question: str = Field(min_length=2, max_length=500)
    document_ids: list[UUID] = Field(min_length=1, max_length=8)
    top_k: int = Field(default=4, ge=1, le=10)
    aspects: list[str] = Field(default_factory=list, max_length=4)

    @field_validator("document_ids")
    @classmethod
    def distinct(cls, ids):
        return Documents.distinct(ids)

    @field_validator("aspects")
    @classmethod
    def valid_aspects(cls, values):
        if any(not v or len(v) > 240 for v in values):
            raise ValueError("Each aspect must be between 1 and 240 characters.")
        return values
