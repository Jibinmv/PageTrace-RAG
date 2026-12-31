import tomllib
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]


class OllamaSettings(BaseModel):
    base_url: Literal["http://127.0.0.1:11434", "http://localhost:11434"]
    model: str = Field(min_length=1, pattern=r"^[a-zA-Z0-9._:/-]+$")
    num_ctx: int = Field(ge=2048, le=4096)
    num_thread: int = Field(ge=1, le=8)
    num_gpu: Literal[0]
    num_batch: int = Field(ge=1, le=256)
    num_predict: int = Field(ge=32, le=512)
    keep_alive: int = Field(ge=0, le=300)
    timeout_seconds: int = Field(ge=1, le=600)


class RagSettings(BaseModel):
    top_k: int = Field(ge=1, le=10)
    min_similarity: float = Field(ge=0, le=1)
    context_bytes: int = Field(ge=256, le=1400)
    history_turns: int = Field(ge=1, le=6)


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    data_dir: Path = ROOT / "data"
    log_dir: Path = ROOT / "logs"
    tokenizer: Path
    model: Path
    ollama: OllamaSettings
    rag: RagSettings
    threads: int = Field(ge=1, le=8)
    batch_size: int = Field(ge=1, le=32)
    max_upload_bytes: int = Field(gt=0, le=100 * 1024**2)
    max_pages: int = Field(gt=0)
    max_text_chars: int = Field(gt=0)
    max_page_chars: int = Field(gt=0)
    max_chunks: int = Field(gt=0)
    chunk_tokens: int = Field(ge=2, le=254)
    overlap_tokens: int = Field(ge=0)

    @model_validator(mode="after")
    def check_limits(self) -> Self:
        if self.overlap_tokens >= self.chunk_tokens:
            raise ValueError("Overlap must be smaller than the chunk size.")
        for path in (self.data_dir, self.log_dir, self.tokenizer, self.model):
            if not path.is_absolute() or not path.resolve().is_relative_to(ROOT):
                raise ValueError("Backend paths must be inside the project.")
        return self


def settings(**overrides) -> Settings:
    config = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
    model = config["minilm"]
    directory = ROOT / model["directory"]
    values = dict(
        config["backend"],
        ollama=config["ollama"],
        rag=config["rag"],
        tokenizer=directory / model["tokenizer"],
        model=directory / model["model"],
        threads=model["threads"],
        batch_size=model["batch_size"],
    )
    return Settings.model_validate(values | overrides)
