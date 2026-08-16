"""The rule layer: retrieval proposes, these rules dispose.

Each precedent's `bounds` maps rule keys to limits. Rules extract numbers and
signals from the deviation's NEW text and check them. Three outcomes:
"pass", "violation", "unparseable" — and both non-pass outcomes mean RED.
Unknown rule keys are unparseable, not skipped: a limit we cannot enforce
must not silently count as enforced.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
_CAP_REMOVAL_RE = re.compile(r"unlimited|no cap|without limit|not (?:be )?limited", re.I)
_AMOUNT_RE = re.compile(r"(?:gbp|£)\s*([\d,]+)", re.I)
_YEAR_DIGIT_RE = re.compile(r"\((\d+)\)\s*year|(\d+)\s*year", re.I)


@dataclass(frozen=True)
class BoundsResult:
    status: str  # "pass" | "violation" | "unparseable"
    reason: str


def extract_years(text: str) -> list[int]:
    years = [int(a or b) for a, b in _YEAR_DIGIT_RE.findall(text)]
    if not years:
        years = [
            n for w, n in _WORD_NUMBERS.items()
            if re.search(rf"\b{w}\b[^.]*?\byears?\b", text, re.I)
        ]
    return years


def extract_gbp_amounts(text: str) -> list[int]:
    return [int(m.replace(",", "")) for m in _AMOUNT_RE.findall(text)]


def _check_term_years_max(limit, new_text: str) -> BoundsResult:
    years = extract_years(new_text)
    if not years:
        return BoundsResult("unparseable", "no term length found in deviation text")
    worst = max(years)
    if worst <= limit:
        return BoundsResult("pass", f"term {worst}y within accepted maximum {limit}y")
    return BoundsResult("violation", f"term {worst}y exceeds accepted maximum {limit}y")


def _check_cap_max(limit, new_text: str) -> BoundsResult:
    if _CAP_REMOVAL_RE.search(new_text):
        return BoundsResult("violation", "liability cap removed/unlimited — never acceptable")
    amounts = extract_gbp_amounts(new_text)
    if not amounts:
        return BoundsResult("unparseable", "no GBP amount found in deviation text")
    worst = max(amounts)
    if worst <= limit:
        return BoundsResult("pass", f"cap GBP {worst:,} within accepted maximum {limit:,}")
    return BoundsResult("violation", f"cap GBP {worst:,} exceeds accepted maximum {limit:,}")


def _check_cap_min(limit, new_text: str) -> BoundsResult:
    if _CAP_REMOVAL_RE.search(new_text):
        return BoundsResult("violation", "liability cap removed/unlimited — never acceptable")
    amounts = extract_gbp_amounts(new_text)
    if not amounts:
        return BoundsResult("unparseable", "no GBP amount found in deviation text")
    worst = min(amounts)
    if worst >= limit:
        return BoundsResult("pass", f"cap GBP {worst:,} at or above accepted minimum {limit:,}")
    return BoundsResult("violation", f"cap GBP {worst:,} below accepted minimum {limit:,}")


def _check_cap_removal(limit, new_text: str) -> BoundsResult:
    if str(limit).lower() != "never":
        return BoundsResult("unparseable", f"unrecognised cap_removal policy {limit!r}")
    if _CAP_REMOVAL_RE.search(new_text):
        return BoundsResult("violation", "liability cap removed/unlimited — never acceptable")
    return BoundsResult("pass", "cap still present")


def _check_jurisdictions(allowed, new_text: str) -> BoundsResult:
    lowered = new_text.lower()
    hits = [j for j in allowed if j.lower() in lowered]
    if hits:
        return BoundsResult("pass", f"jurisdiction {hits[0]!r} is on the accepted list")
    return BoundsResult(
        "violation", f"no accepted jurisdiction found in deviation (accepted: {allowed})"
    )


def _refused_ask(limit, new_text: str) -> BoundsResult:
    # A refuse-type bound fires by virtue of the match itself: the counterparty
    # is asking the thing we previously refused.
    return BoundsResult("violation", "matches a previously REFUSED ask — counter per precedent")


def _informational(limit, new_text: str) -> BoundsResult:
    return BoundsResult("pass", "accepted precedent with advisory notes; no numeric limit")


_RULES = {
    "term_years_max": _check_term_years_max,
    "cap_gbp_max": _check_cap_max,
    "cap_gbp_min": _check_cap_min,
    "cap_removal": _check_cap_removal,
    "jurisdictions_allowed": _check_jurisdictions,
    "marked_only_scope": _refused_ask,
    "archival_copies_max": _informational,
    "flow_down_required": _informational,
    "perpetual_survival_scope": _informational,
}


def check_bounds(bounds: dict, new_text: str) -> BoundsResult:
    """Evaluate every bound on a precedent against the deviation's new text.
    Worst outcome wins: any violation -> violation; else any unparseable ->
    unparseable; else pass. Empty bounds pass (an accepted precedent with no
    recorded limits)."""
    if not isinstance(bounds, dict):
        raise TypeError(f"check_bounds expects dict, got {type(bounds).__name__}")
    if not bounds:
        return BoundsResult("pass", "no limits recorded on this precedent")

    results: list[BoundsResult] = []
    for key, limit in bounds.items():
        rule = _RULES.get(key)
        if rule is None:
            results.append(
                BoundsResult("unparseable", f"unknown bound key {key!r} — cannot enforce, fail closed")
            )
        else:
            results.append(rule(limit, new_text))

    for status in ("violation", "unparseable"):
        for r in results:
            if r.status == status:
                return r
    return results[0] if len(results) == 1 else BoundsResult(
        "pass", "; ".join(r.reason for r in results)
    )
