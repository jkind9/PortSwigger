"""p5 orchestration: which clauses get which LLM treatment.

Judged: every clause whose text differs from its template counterpart and is
not already RED - cosmetic rows (the blind-spot zone) and AMBER deviations.
Exact matches are skipped on principle: identical text cannot hide semantics.
Drafted: every AMBER with a precedent suggested response.
"""
from __future__ import annotations

from pathlib import Path

from pipeline.p1_parsing import ParsedDocument

from .autofill import draft_reply
from .client import OllamaClient
from .judge import judge_clause

# Committed cached model responses from the SYNTHETIC demo run. Cached
# prompts contain the (synthetic) contract text by design, which is why
# real-contract runs must point --cache-dir somewhere untracked (see README).
DEFAULT_CACHE = Path(__file__).parent.parent.parent / "fixtures" / "llm_cache"


def annotate_contract(
    result: dict,
    template: ParsedDocument,
    model: str,
    cache_dir: Path | None = None,
    transport=None,
    internal_names: tuple[str, ...] = (),
) -> list[dict]:
    client = OllamaClient(model, cache_dir or DEFAULT_CACHE, transport=transport)
    template_text = {c.ordinal: c.text for c in template.clauses}

    annotations: list[dict] = []
    for clause in result["clauses"]:
        needs_judging = clause["status"] != "match" and clause["rag"] != "RED"
        if needs_judging:
            annotation = judge_clause(
                client,
                template_text[clause["template_clause"]],
                clause["text"],
                clause["rag"],
                clause["ordinal"],
                known_reason=clause["reason"] if clause["rag"] == "AMBER" else None,
            )
            if annotation is not None:
                annotations.append(annotation)
        if clause["rag"] == "AMBER" and clause["suggested_response"]:
            annotations.append(
                draft_reply(
                    client,
                    clause["heading"] or f"clause {clause['ordinal']}",
                    clause["text"],
                    clause["suggested_response"],
                    clause["ordinal"],
                    basis=clause["reason"] or "",
                    internal_names=internal_names,
                )
            )
    return annotations
