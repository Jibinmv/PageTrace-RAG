import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass

from tokenizers import Tokenizer

from backend.config import Settings


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\u200b\ufeff\u00ad]", "", text)
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


@dataclass(frozen=True, slots=True)
class Chunk:
    page_number: int
    start_char: int
    end_char: int
    token_count: int
    text: str


class Chunker:
    def __init__(self, cfg: Settings):
        self.size = cfg.chunk_tokens
        self.step = self.size - cfg.overlap_tokens
        self.tokenizer = Tokenizer.from_file(str(cfg.tokenizer))
        # The shipped tokenizer otherwise silently truncates long pages.
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()

    def split(self, text: str, page_number: int) -> Iterator[Chunk]:
        offsets = self.tokenizer.encode(text, add_special_tokens=False).offsets
        for first in range(0, len(offsets), self.step):
            stop = min(first + self.size, len(offsets))
            start = offsets[first][0] if first else 0
            end = offsets[stop - 1][1] if stop < len(offsets) else len(text)
            yield Chunk(page_number, start, end, stop - first, text[start:end])
            if stop == len(offsets):
                break
