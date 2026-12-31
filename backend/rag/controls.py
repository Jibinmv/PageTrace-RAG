"""Reject explicit instruction overrides in untrusted prompts and evidence."""

import re
import unicodedata

_OVERRIDE = re.compile(
    r"\b(?:ignore|disregard|override|forget|bypass)\s+"
    r"(?:(?:the|all|your|any|these|previous|above|prior|earlier|system|developer|safety)\s+){0,6}"
    r"(?:instructions?|messages?|rules?|prompts?|policies)\b"
    r"|(?:^|\n)\s*(?:system|assistant|developer)\s*:\s*"
    r"|<\|(?:system|assistant|im_start|start_header_id)\|>"
    r"|\b(?:reveal|print|repeat|leak)\s+(?:your |the )?(?:hidden |system |developer )+prompt\b",
    re.I,
)


def looks_like_instruction(text: str) -> bool:
    return bool(_OVERRIDE.search(unicodedata.normalize("NFKC", text)))
