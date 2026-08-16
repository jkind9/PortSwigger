"""Assemble the p2 artifact and answer the one safety question:
green_preconditions_met. GREEN is a conjunction - full structural coverage in
both directions, a recognised document type, zero parse anomalies, and every
clause either matching or provably cosmetic. Any doubt is False.
The artifact shape is the contract documented in README.md.
"""
from __future__ import annotations

from pipeline.p1_parsing import ParsedDocument

from .alignment import align
from .diff import classify


def build_deviation_artifact(contract: ParsedDocument, template: ParsedDocument) -> dict:
    alignment = align(contract, template)
    template_by_ordinal = {t.ordinal: t for t in template.clauses}
    contract_by_ordinal = {c.ordinal: c for c in contract.clauses}

    clause_rows = []
    for pair in alignment.pairs:
        diff = classify(
            template_by_ordinal[pair.template_ordinal].text,
            contract_by_ordinal[pair.contract_ordinal].text,
        )
        clause_rows.append(
            {
                "ordinal": pair.contract_ordinal,
                "heading": contract_by_ordinal[pair.contract_ordinal].heading,
                "text": contract_by_ordinal[pair.contract_ordinal].text,
                "template_text": template_by_ordinal[pair.template_ordinal].text,
                "template_clause": pair.template_ordinal,
                "similarity": diff.similarity,
                "status": diff.status,
                "delta": diff.delta,
            }
        )

    all_covered = not alignment.unmatched_contract and not alignment.missing_template
    all_benign = all(row["status"] in ("match", "cosmetic") for row in clause_rows)
    green = (
        all_covered
        and all_benign
        and not contract.anomalies
        and contract.doc_type != "unknown"
    )

    return {
        "source_file": contract.source_file,
        "counterparty": contract.counterparty,
        "doc_type": contract.doc_type,
        "anomalies": [{"code": a.code, "detail": a.detail} for a in contract.anomalies],
        "clauses": clause_rows,
        "missing_template_clauses": list(alignment.missing_template),
        "unmatched_contract_clauses": list(alignment.unmatched_contract),
        "green_preconditions_met": green,
    }
