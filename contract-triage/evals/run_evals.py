"""Score the pipeline against evals/ground_truth.json and write results.md.

Three layers are scored separately, because they make different claims:
- legal truth (expected_legal_overall): what a lawyer would say;
- the deterministic layer (expected_deterministic_overall): what similarity +
  bounds are documented to do, including the known party-swap miss;
- with the local model (expected_with_llm): initial verdicts plus
  escalation-only model checks, read from the committed run artifacts.

Usage: python evals/run_evals.py            (runs the pipeline in-process)
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from pipeline.p1_parsing import parse_document
from pipeline.p2_deviation import build_deviation_artifact
from pipeline.p2_deviation import alignment as p2_alignment
from pipeline.p2_deviation import diff as p2_diff
from pipeline.p3_matching import VectorIndex, match_deviations
from pipeline.p4_prioritisation import contract_result

GROUND_TRUTH = json.loads((REPO / "evals" / "ground_truth.json").read_text(encoding="utf-8"))
RAG_SEV = {"GREEN": 0, "AMBER": 1, "RED": 2}


def evaluate_contract(name: str, template, index, headings) -> dict:
    parsed = parse_document(REPO / "data" / "sample_contracts" / name)
    deviations = build_deviation_artifact(parsed, template)
    matches = match_deviations(deviations, index)
    return contract_result(deviations, matches, headings)


def run_deterministic() -> dict[str, dict]:
    template = parse_document(REPO / "data" / "templates" / "nda_house_template.txt")
    headings = {c.ordinal: c.heading or "?" for c in template.clauses}
    index = VectorIndex(
        json.loads((REPO / "data" / "precedents.json").read_text(encoding="utf-8"))
    )
    return {name: evaluate_contract(name, template, index, headings) for name in GROUND_TRUTH}


def load_llm_annotations() -> dict[str, list[dict]]:
    out = {}
    ann_dir = REPO / "output" / "05_annotations"
    for name in GROUND_TRUTH:
        path = ann_dir / f"{name[:-4]}.json"
        out[name] = (
            json.loads(path.read_text(encoding="utf-8"))["annotations"] if path.exists() else []
        )
    return out


def clause_confusion(results: dict[str, dict]) -> tuple[Counter, list[str]]:
    """(expected_rag, actual_rag) counts vs DETERMINISTIC clause expectations,
    plus a list of mismatch descriptions."""
    confusion: Counter = Counter()
    mismatches: list[str] = []
    for name, expected in GROUND_TRUTH.items():
        actual_by_ordinal = {c["ordinal"]: c["rag"] for c in results[name]["clauses"]}
        finding_details = " | ".join(f["detail"] for f in results[name]["findings"])
        for ordinal, exp in expected["clauses"].items():
            actual = actual_by_ordinal.get(int(ordinal))
            if actual is None:
                # An unmatched clause surfaces as a RED structural finding, not a clause row.
                actual = "RED" if f"contract clause {ordinal} " in finding_details else "MISSING"
            confusion[(exp["rag"], actual)] += 1
            if exp["rag"] != actual:
                mismatches.append(f"{name} clause {ordinal}: expected {exp['rag']}, got {actual}")
        for t_ordinal, exp in expected.get("missing_template_clauses", {}).items():
            found = f"template clause {t_ordinal} " in finding_details
            confusion[(exp["rag"], "RED" if found else "MISSING")] += 1
            if not found:
                mismatches.append(
                    f"{name}: deleted template clause {t_ordinal} not surfaced as a finding"
                )
    return confusion, mismatches


def headline_metrics(results: dict[str, dict], annotations: dict[str, list[dict]]) -> dict:
    m: dict = {}

    det_overall = {n: results[n]["overall"] for n in GROUND_TRUTH}
    m["deterministic_overall_correct"] = sum(
        det_overall[n] == g["expected_deterministic_overall"] for n, g in GROUND_TRUTH.items()
    )

    # False greens measured against LEGAL truth: the headline safety number.
    m["false_greens_vs_legal"] = [
        n for n, g in GROUND_TRUTH.items()
        if g["expected_legal_overall"] != "GREEN" and det_overall[n] == "GREEN"
    ]
    # ...and against wording deviations only (excludes the documented probe).
    m["false_greens_vs_wording"] = [
        n for n in m["false_greens_vs_legal"] if "probe" not in GROUND_TRUTH[n]
    ]

    def effective(name: str) -> str:
        rags = [det_overall[name]] + [
            a["escalated_to"] for a in annotations[name] if a["kind"] == "escalation"
        ]
        return max(rags, key=RAG_SEV.get)

    m["with_llm_overall_correct"] = sum(
        effective(n) == g["expected_with_llm"] for n, g in GROUND_TRUTH.items()
    )
    m["llm_false_escalations"] = [
        f"{n} c{a['ordinal']}"
        for n, anns in annotations.items()
        for a in anns
        if a["kind"] == "escalation"
        and GROUND_TRUTH[n]["clauses"].get(str(a["ordinal"]), {}).get("rag_with_llm") != a["escalated_to"]
    ]

    # Retrieval quality on clauses with an expected precedent.
    hits3, hits1, total = 0, 0, 0
    for name, g in GROUND_TRUTH.items():
        rows = {r["ordinal"]: r for r in results[name].get("clauses", [])}
        for ordinal, exp in g["clauses"].items():
            if "expected_precedent" not in exp:
                continue
            total += 1
            reason = rows.get(int(ordinal), {}).get("reason") or ""
            suggested = rows.get(int(ordinal), {}).get("suggested_response") or ""
            cited = f"{reason} {suggested}"
            if f"[{exp['expected_precedent']}]" in cited or exp["expected_precedent"] in cited:
                hits1 += 1
    m["expected_precedent_cited_top1"] = (hits1, total)

    # Attention metric: items a human must read, over all reviewable items.
    # An item is a clause row or a structural finding (e.g. a deleted template
    # clause), so findings count on both sides of the fraction.
    total_findings = sum(len(r["findings"]) for r in results.values())
    total_items = sum(len(r["clauses"]) for r in results.values()) + total_findings
    needs_reading = sum(
        1 for r in results.values() for c in r["clauses"] if c["rag"] != "GREEN"
    ) + total_findings
    m["attention"] = (needs_reading, total_items)
    return m


def threshold_sensitivity() -> list[str]:
    """Sweep the two calibrated floors and report verdict stability."""
    lines = []
    template = parse_document(REPO / "data" / "templates" / "nda_house_template.txt")
    headings = {c.ordinal: c.heading or "?" for c in template.clauses}
    index = VectorIndex(
        json.loads((REPO / "data" / "precedents.json").read_text(encoding="utf-8"))
    )
    baseline_cosmetic, baseline_align = p2_diff.COSMETIC_FLOOR, p2_alignment.ALIGN_FLOOR
    try:
        for cosmetic in (0.90, 0.93, 0.95, 0.97, 0.99):
            for align_floor in (0.40, 0.50, 0.60):
                p2_diff.COSMETIC_FLOOR = cosmetic
                p2_alignment.ALIGN_FLOOR = align_floor
                overalls = tuple(
                    evaluate_contract(n, template, index, headings)["overall"]
                    for n in GROUND_TRUTH
                )
                expected = tuple(
                    g["expected_deterministic_overall"] for g in GROUND_TRUTH.values()
                )
                status = "stable" if overalls == expected else f"CHANGED -> {overalls}"
                lines.append(f"cosmetic={cosmetic:.2f} align={align_floor:.2f}: {status}")
    finally:
        p2_diff.COSMETIC_FLOOR = baseline_cosmetic
        p2_alignment.ALIGN_FLOOR = baseline_align
    return lines


def main() -> int:
    results = run_deterministic()
    annotations = load_llm_annotations()
    confusion, mismatches = clause_confusion(results)
    metrics = headline_metrics(results, annotations)
    sensitivity = threshold_sensitivity()

    from mutate import run_mutations

    mutation_lines, mutation_summary = run_mutations()

    report = _render_results(confusion, mismatches, metrics, sensitivity, mutation_lines, mutation_summary)
    (REPO / "evals" / "results.md").write_text(report, encoding="utf-8")
    print(report)

    hard_fail = bool(metrics["false_greens_vs_wording"]) or bool(mismatches)
    return 1 if hard_fail else 0


def _render_results(confusion, mismatches, m, sensitivity, mutation_lines, mutation_summary) -> str:
    order = ("GREEN", "AMBER", "RED")
    matrix_rows = "\n".join(
        "| expected " + e + " | " + " | ".join(str(confusion.get((e, a), 0)) for a in order) + " |"
        for e in order
    )
    needs, total = m["attention"]
    hits1, total_prec = m["expected_precedent_cited_top1"]
    return f"""# Eval results

Generated by `python evals/run_evals.py` against `ground_truth.json`.

## Clause-level confusion (deterministic layer vs its own documented expectations)

| | got GREEN | got AMBER | got RED |
|---|---|---|---|
{matrix_rows}

Mismatches: {len(mismatches)}{''.join(chr(10) + '- ' + x for x in mismatches)}

## Headline metrics

| metric | result |
|---|---|
| deterministic overall verdicts correct | {m['deterministic_overall_correct']}/6 |
| **false greens vs LEGAL truth** | **{len(m['false_greens_vs_legal'])}** ({m['false_greens_vs_legal'] or 'none'}) |
| false greens vs wording deviations (probe excluded) | {len(m['false_greens_vs_wording'])} (hard requirement: 0) |
| overall verdicts correct WITH local model (review priority) | {m['with_llm_overall_correct']}/6 |
| model-check false escalations (vs clause ground truth) | {len(m['llm_false_escalations'])} ({m['llm_false_escalations'] or 'none'}) |
| expected precedent cited on ambers/refusals | {hits1}/{total_prec} |
| items needing human attention (clause rows + structural findings) | {needs} of {total} ({100 - round(100 * needs / total)}% need no reading) |

## Known limitations

The false green against legal truth is contract 04, the single-word party-role swap. Text
similarity cannot see it: the change trips no keyword check and keeps similarity around
0.985. This blind spot is documented in PLAN.md and pinned by a test. The local-model
check catches it, which is why the with-model row above reaches 6/6. The miss is counted
against legal truth rather than excluded, so the limitation stays visible in the headline
number.

The rules that check numbers and negation in clause text are regular-expression level.
Wording they cannot parse is routed to a human (RED), so their failure mode is extra
review work, not a bad contract passing.

One generated mutant misses its derived verdict: `negation_dropped` (deleting "not" from
"not disclose") lands AMBER instead of RED. The change is detected and forced to a
deviation, but retrieval then matches the disclosure-scope precedent and its limits pass.
The clause is still read by a human with a citation attached (never GREEN); the cost is
that it ranks below the true REDs. Running the semantic model check over all deviations,
not just near-identical and AMBER clauses, is the likely fix and is left as future work
rather than patched to make this report clean.

## Threshold sensitivity

Cosmetic floor and alignment floor swept around their calibrated values
(0.95 / 0.50); "stable" = all six deterministic overall verdicts unchanged.

```
{chr(10).join(sensitivity)}
```

## Generated mutation set

{mutation_summary}

```
{chr(10).join(mutation_lines)}
```

## Deliberate-break checks (test-suite evidence)

Code breaks made on purpose during development, each reverted after confirming the suite
caught it:

| stage | break | caught by |
|---|---|---|
| p1 | `normalise()` lower-cases text | test_case_is_preserved... (+4 more) |
| p1 | clause-marker regex loses its line anchor | test_midline_number_period_does_not_split_a_clause |
| p2 | keyword tripwire check disabled | test_term_change_is_deviation... , test_inserted_negation_is_deviation |
| p3 | family-wide absolute prohibition check disabled | test_marked_only_definition_lands_red_citing_the_refusal |
| p5 | escalation-only severity comparison removed | test_attempted_downgrade_is_structurally_discarded, test_sideways_move_is_discarded |
"""


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    raise SystemExit(main())
