"""p3 orchestration: deviations artifact -> matches artifact (README schema).

Verdict logic per deviation, in order:
1. No precedents in the clause family, or best similarity below the novelty
   floor -> RED (novel).
2. Absolute prohibitions (cap_removal, refuse-type bounds) are policy, not
   per-precedent: they are checked across EVERY precedent in the family, so a
   deviation cannot dodge a "never" by top-1-matching a different precedent.
3. Otherwise the top-1 precedent's bounds decide: pass -> AMBER with a
   templated suggested response; violation/unparseable -> RED with the reason.
"""
from __future__ import annotations

from .bounds import BoundsResult, check_bounds, extract_gbp_amounts, extract_years
from .vector_index import Retrieved, VectorIndex

NOVELTY_FLOOR = 0.05  # tf-idf cosine below this = no meaningful family match
_ABSOLUTE_KEYS = ("cap_removal", "marked_only_scope")


def deviation_direction(template_text: str, contract_text: str) -> str | None:
    """'increase' / 'decrease' when both sides carry comparable numbers
    (GBP amounts preferred, then year terms), else None. This is what lets a
    cap RAISE cite the cap-raise precedent instead of the textually-similar
    cap-lowering one."""
    for extractor in (extract_gbp_amounts, extract_years):
        old_vals, new_vals = extractor(template_text), extractor(contract_text)
        if old_vals and new_vals:
            old_v, new_v = max(old_vals), max(new_vals)
            if new_v > old_v:
                return "increase"
            if new_v < old_v:
                return "decrease"
            return None
    return None


def _rerank_by_direction(
    retrieved: list[Retrieved], index: VectorIndex, direction: str | None
) -> list[Retrieved]:
    """Stable promotion of direction-matching precedents. Precedents without
    a direction are unaffected; with no detectable direction, order stands."""
    if direction is None:
        return retrieved

    def matches(r: Retrieved) -> bool:
        return index.precedent(r.precedent_id).get("direction") == direction

    promoted = [r for r in retrieved if matches(r)] + [r for r in retrieved if not matches(r)]
    return [
        Retrieved(precedent_id=r.precedent_id, similarity=r.similarity, rank=i + 1)
        for i, r in enumerate(promoted)
    ]


# Bounds rules verify the RESULTING clause state (full text - it carries the
# units and context the edit tokens lack: "three (3) YEARS", "GBP 250,000"),
# while retrieval queries the focused delta, which discriminates better.


def _suggested_response(precedent: dict) -> str:
    return (
        f"Closest precedent {precedent['id']} ({precedent['counterparty']}, "
        f"{precedent['agreed_on']}): {precedent['agreed_outcome']}"
    )


def _absolute_check(index: VectorIndex, template_clause: int, new_text: str) -> BoundsResult | None:
    """Family-wide prohibitions: any 'never'/refuse bound violated by this
    deviation kills it regardless of which precedent ranked first."""
    for p in index.family(template_clause):
        absolutes = {k: v for k, v in p.get("bounds", {}).items() if k in _ABSOLUTE_KEYS}
        if not absolutes:
            continue
        result = check_bounds(absolutes, new_text)
        if result.status == "violation":
            return BoundsResult("violation", f"[{p['id']}] {result.reason}")
    return None


def match_deviations(deviation_artifact: dict, index: VectorIndex) -> dict:
    rows = []
    for clause in deviation_artifact["clauses"]:
        if clause["status"] != "deviation":
            continue
        family = clause["template_clause"]
        new_text = clause["text"]
        direction = deviation_direction(clause["template_text"], new_text)
        retrieved = _rerank_by_direction(
            index.query(clause["delta"], family, k=3), index, direction
        )

        row = {
            "ordinal": clause["ordinal"],
            "template_clause": family,
            "retrieved": [
                {"precedent": r.precedent_id, "similarity": r.similarity, "rank": r.rank}
                for r in retrieved
            ],
        }

        absolute = _absolute_check(index, family, new_text)
        if absolute is not None:
            row |= {"bounds_check": "violation", "rag": "RED", "reason": absolute.reason,
                    "suggested_response": None}
        elif not retrieved or retrieved[0].similarity < NOVELTY_FLOOR:
            row |= {"bounds_check": "not_reached", "rag": "RED",
                    "reason": "novel deviation - no precedent in this clause family",
                    "suggested_response": None}
        else:
            top = index.precedent(retrieved[0].precedent_id)
            result = check_bounds(top.get("bounds", {}), new_text)
            if result.status == "pass":
                row |= {"bounds_check": "pass", "rag": "AMBER",
                        "reason": result.reason,
                        "suggested_response": _suggested_response(top)}
            else:
                row |= {"bounds_check": result.status, "rag": "RED",
                        "reason": f"[{top['id']}] {result.reason}",
                        "suggested_response": None}
        rows.append(row)

    return {"source_file": deviation_artifact["source_file"], "deviations": rows}
