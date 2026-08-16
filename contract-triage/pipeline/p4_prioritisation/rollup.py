"""Roll-up: clause verdicts -> one contract verdict, fail closed.

Worst clause wins. Structural findings (missing template clause, unmatched
contract clause) are RED rows in their own right. A contract with no
deviations but with parse anomalies or an unknown type is AMBER, never GREEN:
"we found nothing wrong" and "we can vouch for this document" are different
claims, and only the second earns a fast-track.
"""
from __future__ import annotations

RAG_ORDER = {"GREEN": 0, "AMBER": 1, "RED": 2}

# Which clause hurts most when it goes amber: liability and the definition of
# confidentiality outrank housekeeping clauses. Keyed by TEMPLATE ordinal.
RISK_WEIGHT = {1: 1, 2: 8, 3: 4, 4: 2, 5: 5, 6: 6, 7: 10, 8: 3, 9: 2, 10: 5}


def effective_rag(result: dict) -> str:
    """Return a genuine raised priority; ignore sideways or lower opinions."""
    overall = result["overall"]
    second = result.get("second_opinion")
    if second in RAG_ORDER and RAG_ORDER[second] > RAG_ORDER[overall]:
        return second
    return overall


def worst(rags: list[str]) -> str:
    if not rags:
        return "GREEN"
    unknown = set(rags) - set(RAG_ORDER)
    if unknown:
        raise ValueError(f"unknown RAG value(s): {sorted(unknown)}")
    return max(rags, key=lambda r: RAG_ORDER[r])


def contract_result(
    deviation_artifact: dict, matches_artifact: dict, template_headings: dict[int, str]
) -> dict:
    match_by_ordinal = {m["ordinal"]: m for m in matches_artifact["deviations"]}

    clause_rows = []
    for clause in deviation_artifact["clauses"]:
        if clause["status"] in ("match", "cosmetic"):
            rag, reason, suggested = "GREEN", None, None
        else:
            m = match_by_ordinal[clause["ordinal"]]
            rag, reason, suggested = m["rag"], m["reason"], m["suggested_response"]
        clause_rows.append(
            {
                "ordinal": clause["ordinal"],
                "heading": clause["heading"],
                "text": clause["text"],
                "template_clause": clause["template_clause"],
                "similarity": clause["similarity"],
                "status": clause["status"],
                "rag": rag,
                "reason": reason,
                "suggested_response": suggested,
                "delta": clause["delta"],
            }
        )

    findings = []
    for t_ordinal in deviation_artifact["missing_template_clauses"]:
        findings.append(
            {
                "rag": "RED",
                "detail": (
                    f"template clause {t_ordinal} ({template_headings.get(t_ordinal, '?')}) "
                    "is missing from this contract; a deleted protective clause"
                ),
            }
        )
    for c_ordinal in deviation_artifact["unmatched_contract_clauses"]:
        findings.append(
            {
                "rag": "RED",
                "detail": f"contract clause {c_ordinal} has no template counterpart; novel clause",
            }
        )
    for anomaly in deviation_artifact["anomalies"]:
        findings.append({"rag": "AMBER", "detail": f"parse anomaly: {anomaly['detail']}"})
    if deviation_artifact["doc_type"] == "unknown":
        findings.append({"rag": "AMBER", "detail": "unrecognised document type"})

    overall = worst([r["rag"] for r in clause_rows] + [f["rag"] for f in findings])
    if overall == "GREEN" and not deviation_artifact["green_preconditions_met"]:
        overall = "AMBER"  # belt and braces: nothing flagged, but preconditions unmet

    amber_weight = max(
        (
            RISK_WEIGHT.get(r["template_clause"], 0)
            for r in clause_rows
            if r["rag"] == "AMBER"
        ),
        default=0,
    )
    reasons = [f["detail"] for f in findings] + [
        f"clause {r['ordinal']} ({r['heading']}): {r['reason']}"
        for r in clause_rows
        if r["rag"] in ("AMBER", "RED")
    ]

    return {
        "contract": deviation_artifact["source_file"],
        "counterparty": deviation_artifact["counterparty"],
        "overall": overall,
        "amber_weight": amber_weight,
        "reasons": reasons,
        "clauses": clause_rows,
        "findings": findings,
    }


def build_queue(results: list[dict]) -> dict:
    """RED first (most red items first), then AMBER by risk weight, then GREEN.

    A p5 second opinion participates in ORDERING at its escalated severity -
    a GREEN the judge flagged RED must not sit at the bottom of the queue -
    but the base verdict is never rewritten: the row shows both."""

    def sort_key(r: dict):
        reds = sum(1 for c in r["clauses"] if c["rag"] == "RED") + sum(
            1 for f in r["findings"] if f["rag"] == "RED"
        )
        return (
            -RAG_ORDER[effective_rag(r)],
            -reds,
            -r["amber_weight"],
            r["contract"],
        )

    ordered = sorted(results, key=sort_key)
    return {
        "queue": [
            {
                "position": i + 1,
                "contract": r["contract"],
                "counterparty": r["counterparty"],
                "overall": r["overall"],
                "second_opinion": r.get("second_opinion"),
                "reasons": r["reasons"],
            }
            for i, r in enumerate(ordered)
        ]
    }
