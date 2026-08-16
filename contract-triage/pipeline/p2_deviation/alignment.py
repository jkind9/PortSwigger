"""Clause alignment: map each contract clause to its template counterpart by
CONTENT, not ordinal — a renumbered document must still align. Greedy
best-match: highest-similarity pairs claim their template clause first; a
contract clause whose best available match is below the floor is unmatched
(novel), and template clauses nobody claims are missing (possible deletion).
Both lists feed the fail-closed GREEN preconditions.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

from pipeline.p1_parsing import Clause, ParsedDocument, normalise

ALIGN_FLOOR = 0.5  # below this, a clause has no template counterpart


@dataclass(frozen=True)
class AlignedPair:
    contract_ordinal: int
    template_ordinal: int
    similarity: float


@dataclass(frozen=True)
class AlignmentResult:
    pairs: tuple[AlignedPair, ...]
    unmatched_contract: tuple[int, ...]  # contract ordinals with no counterpart
    missing_template: tuple[int, ...]  # template ordinals nothing aligned to


def similarity(a: str, b: str) -> float:
    """Character-level ratio on normalised text, in [0, 1]. autojunk is
    disabled: its popular-character heuristic silently degrades ratios on
    clause-length text, and a depressed ratio here means a wrong alignment."""
    if not isinstance(a, str) or not isinstance(b, str):
        raise TypeError("similarity expects two strings")
    return SequenceMatcher(None, normalise(a), normalise(b), autojunk=False).ratio()


def _pair_score(c: Clause, t: Clause) -> float:
    """Headings carry the alignment when bodies diverge: a rewritten
    Liability clause still says "Liability", while a genuinely novel clause
    matches no heading. Equal weight; body-only when either heading is absent."""
    body = similarity(c.text, t.text)
    if c.heading is None or t.heading is None:
        return body
    return 0.5 * similarity(c.heading, t.heading) + 0.5 * body


def align(contract: ParsedDocument, template: ParsedDocument) -> AlignmentResult:
    scored = [
        (_pair_score(c, t), c.ordinal, t.ordinal)
        for c in contract.clauses
        for t in template.clauses
    ]
    scored.sort(key=lambda s: (-s[0], s[1], s[2]))

    used_contract: set[int] = set()
    used_template: set[int] = set()
    pairs: list[AlignedPair] = []
    for score, c_ord, t_ord in scored:
        if score < ALIGN_FLOOR:
            break  # sorted descending: nothing below the floor may pair
        if c_ord in used_contract or t_ord in used_template:
            continue
        pairs.append(AlignedPair(c_ord, t_ord, round(score, 4)))
        used_contract.add(c_ord)
        used_template.add(t_ord)

    pairs.sort(key=lambda p: p.contract_ordinal)
    return AlignmentResult(
        pairs=tuple(pairs),
        unmatched_contract=tuple(
            c.ordinal for c in contract.clauses if c.ordinal not in used_contract
        ),
        missing_template=tuple(
            t.ordinal for t in template.clauses if t.ordinal not in used_template
        ),
    )
