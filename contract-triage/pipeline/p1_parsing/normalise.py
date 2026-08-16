"""Text normalisation for comparison.

The canonical document keeps clause text as written (the lawyer must see the
original); this function is what p2 applies to BOTH sides before comparing, so
cosmetic differences (smart quotes, dashes, whitespace) never register as
deviations. Case is deliberately preserved: defined terms are case-sensitive
("Disclosing Party" vs "disclosing party" is a real difference).
"""
from __future__ import annotations

import re

_CHAR_MAP = {
    "“": '"',  # left double smart quote
    "”": '"',  # right double smart quote
    "‘": "'",  # left single smart quote
    "’": "'",  # right single smart quote / apostrophe
    "–": "-",  # en dash
    "—": "-",  # em dash
    " ": " ",  # non-breaking space
}

_WHITESPACE_RE = re.compile(r"\s+")


def normalise(text: str) -> str:
    if not isinstance(text, str):
        raise TypeError(f"normalise expects str, got {type(text).__name__}")
    for smart, plain in _CHAR_MAP.items():
        text = text.replace(smart, plain)
    return _WHITESPACE_RE.sub(" ", text).strip()
