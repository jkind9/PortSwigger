"""Cosmetic vs material: the safety-critical classification.

Exact match after normalisation is a match. Anything else is compared at
word level; it may pass as cosmetic ONLY if similarity is high AND no changed
token trips the wire. The tripwire encodes what character similarity cannot
see: numbers (a cap or term change is tiny in characters, enormous in
meaning) and negation/modal words (inserting "not" flips an obligation).
Everything else is a deviation, and the delta (removed -> added tokens) is
what p3 embeds and bounds-checks. Known limit, by design: a defined-term swap
("Disclosing" for "Receiving") trips nothing — that is the characterised
blind spot the p5 judge exists for.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

from pipeline.p1_parsing import normalise

COSMETIC_FLOOR = 0.95

_NEGATION_AND_MODAL = {
    "not", "no", "never", "without", "except", "unless",
    "shall", "may", "must",
}
_NUMBER_WORDS = {
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "twenty", "fifty", "hundred", "thousand", "million",
}


@dataclass(frozen=True)
class ClauseDiff:
    status: str  # "match" | "cosmetic" | "deviation"
    similarity: float
    delta: str | None  # None for exact matches


def _tokens(text: str) -> list[str]:
    return normalise(text).split(" ")


def _strip_punct(token: str) -> str:
    return token.strip(".,;:()\"'").lower()


def trips_wire(token: str) -> bool:
    """True if a changed token is one similarity must never wave through."""
    if not isinstance(token, str):
        raise TypeError(f"trips_wire expects str, got {type(token).__name__}")
    bare = _strip_punct(token)
    if any(ch.isdigit() for ch in bare):
        return True
    return bare in _NEGATION_AND_MODAL or bare in _NUMBER_WORDS


def changed_tokens(old: str, new: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Word-level (removed, added) between two texts, after normalisation."""
    old_t, new_t = _tokens(old), _tokens(new)
    removed: list[str] = []
    added: list[str] = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, old_t, new_t).get_opcodes():
        if op in ("delete", "replace"):
            removed.extend(old_t[i1:i2])
        if op in ("insert", "replace"):
            added.extend(new_t[j1:j2])
    return tuple(removed), tuple(added)


def classify(template_text: str, contract_text: str) -> ClauseDiff:
    norm_template, norm_contract = normalise(template_text), normalise(contract_text)
    if norm_template == norm_contract:
        return ClauseDiff(status="match", similarity=1.0, delta=None)

    ratio = SequenceMatcher(None, norm_template, norm_contract).ratio()
    removed, added = changed_tokens(template_text, contract_text)
    delta = f"old: {' '.join(removed) or '<nothing>'} | new: {' '.join(added) or '<nothing>'}"

    tripped = any(trips_wire(t) for t in removed + added)
    if ratio >= COSMETIC_FLOOR and not tripped:
        return ClauseDiff(status="cosmetic", similarity=round(ratio, 4), delta=delta)
    return ClauseDiff(status="deviation", similarity=round(ratio, 4), delta=delta)
