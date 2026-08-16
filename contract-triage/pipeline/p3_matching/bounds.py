"""The rule layer: retrieval proposes, these rules dispose.

Each precedent's `bounds` maps rule keys to limits. Rules extract numbers and
signals from the deviation's NEW text and check them. Three outcomes:
"pass", "violation", "unparseable" - and both non-pass outcomes mean RED.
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
        return BoundsResult("violation", "liability cap removed/unlimited; never acceptable")
    amounts = extract_gbp_amounts(new_text)
    if not amounts:
        return BoundsResult("unparseable", "no GBP amount found in deviation text")
    worst = max(amounts)
    if worst <= limit:
        return BoundsResult("pass", f"cap GBP {worst:,} within accepted maximum {limit:,}")
    return BoundsResult("violation", f"cap GBP {worst:,} exceeds accepted maximum {limit:,}")


def _check_cap_min(limit, new_text: str) -> BoundsResult:
    if _CAP_REMOVAL_RE.search(new_text):
        return BoundsResult("violation", "liability cap removed/unlimited; never acceptable")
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
        return BoundsResult("violation", "liability cap removed/unlimited; never acceptable")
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
    return BoundsResult("violation", "matches a previously REFUSED ask; counter per precedent")


_COPIES_RE = re.compile(
    r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b[^.]*?\bcop(?:y|ies)\b", re.I
)
_FLOW_DOWN_RE = re.compile(r"no less protective|equally protective|flow[- ]down", re.I)
# Negation directly governing "bound" ("need not be bound", "not bound",
# "no obligation to be bound") defeats otherwise-protective wording.
_FLOW_DOWN_NEGATED_RE = re.compile(
    r"\b(?:need\s+not|not|never|no\s+obligation)\s+(?:to\s+)?(?:be\s+)?bound\b", re.I
)
_PERPETUAL_RE = re.compile(r"perpetu|indefinite|in perpetuity|for as long as|without limit of time", re.I)
_TRADE_SECRET_RE = re.compile(r"trade secret", re.I)
# A trade-secret mention only limits the scope when it is restrictive
# ("constituting a trade secret", "trade secrets only", "limited to trade secrets").
_TRADE_SECRET_LIMITED_RE = re.compile(
    r"(?:constitut\w*|only|solely|limited\s+to|in\s+respect\s+of|for)\s+(?:\w+\s+){0,3}?trade\s+secrets?\b"
    r"|trade\s+secrets?\s+only\b",
    re.I,
)
# "All Confidential Information, including trade secrets" is a superset, not a limit.
_BROAD_SCOPE_RE = re.compile(
    r"\b(?:all|any and all|every)\b[^.]{0,80}?\b(?:information|obligations?)\b"
    r"|\bincluding\b[^.]{0,40}?\btrade\s+secrets?\b",
    re.I,
)


def _check_archival_copies(limit, new_text: str) -> BoundsResult:
    raws = _COPIES_RE.findall(new_text)
    if not raws:
        return BoundsResult("unparseable", "no copy count found in deviation text")
    # Worst count wins: "one archival copy and 99 backup copies" is judged on the 99.
    worst = max(int(raw) if raw.isdigit() else _WORD_NUMBERS[raw.lower()] for raw in raws)
    if worst <= limit:
        return BoundsResult("pass", f"{worst} archival cop{'y' if worst == 1 else 'ies'} within accepted maximum {limit}")
    return BoundsResult("violation", f"{worst} copies exceeds accepted maximum {limit}")


def _check_flow_down(limit, new_text: str) -> BoundsResult:
    if limit is not True:
        return BoundsResult("unparseable", f"unrecognised flow_down_required policy {limit!r}")
    if _FLOW_DOWN_NEGATED_RE.search(new_text):
        return BoundsResult(
            "violation", "flow-down (no-less-protective) obligation is explicitly negated"
        )
    if _FLOW_DOWN_RE.search(new_text):
        return BoundsResult("pass", "flow-down protective wording present")
    return BoundsResult(
        "violation", "wider disclosure without flow-down (no-less-protective) wording"
    )


def _check_perpetual_survival(limit, new_text: str) -> BoundsResult:
    if str(limit).lower() != "trade secrets only":
        return BoundsResult("unparseable", f"unrecognised perpetual_survival_scope policy {limit!r}")
    if not _PERPETUAL_RE.search(new_text):
        return BoundsResult("unparseable", "no perpetual/indefinite survival wording found")
    if _BROAD_SCOPE_RE.search(new_text):
        return BoundsResult(
            "violation", "perpetual survival for ALL information; accepted only for trade secrets"
        )
    if _TRADE_SECRET_LIMITED_RE.search(new_text):
        return BoundsResult("pass", "perpetual survival limited to trade secrets; accepted scope")
    if _TRADE_SECRET_RE.search(new_text):
        return BoundsResult(
            "unparseable",
            "trade secrets mentioned but survival scope not clearly limited to them",
        )
    return BoundsResult(
        "violation", "perpetual survival for ALL information; accepted only for trade secrets"
    )


_RULES = {
    "term_years_max": _check_term_years_max,
    "cap_gbp_max": _check_cap_max,
    "cap_gbp_min": _check_cap_min,
    "cap_removal": _check_cap_removal,
    "jurisdictions_allowed": _check_jurisdictions,
    "marked_only_scope": _refused_ask,
    "archival_copies_max": _check_archival_copies,
    "flow_down_required": _check_flow_down,
    "perpetual_survival_scope": _check_perpetual_survival,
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
                BoundsResult("unparseable", f"unknown bound key {key!r}; cannot enforce, fail closed")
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
