"""Generated adversarial mutations of the clean contract, with derived
expectations. Volume the hand-written samples cannot provide: every mutation
is mechanically constructed, so its expected verdict is derivable rather than
authored — the calibration never saw any of these.

Import surface: run_mutations() -> (lines, summary). CLI: python evals/mutate.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from pipeline.p1_parsing import parse_document
from pipeline.p2_deviation import build_deviation_artifact
from pipeline.p3_matching import VectorIndex, match_deviations
from pipeline.p4_prioritisation import contract_result

CLEAN = REPO / "data" / "sample_contracts" / "01_acme_clean.txt"


def _mutants() -> list[tuple[str, str, str]]:
    """(name, mutated_full_text, expected_overall)."""
    base = CLEAN.read_text(encoding="utf-8")
    mutants: list[tuple[str, str, str]] = []

    # 1) Delete each clause outright (renumbering left broken on purpose —
    #    real careless edits do both). Expected RED: missing template clause.
    lines = base.split("\n")
    for ordinal in range(1, 11):
        kept = [l for l in lines if not l.startswith(f"{ordinal}. ")]
        mutants.append((f"delete_clause_{ordinal:02d}", "\n".join(kept), "RED"))

    # 2) Term length changes. <=3y is precedent-accepted (AMBER); above violates.
    for years, word, expected in (
        (3, "three", "AMBER"), (4, "four", "RED"), (5, "five", "RED"), (6, "six", "RED"),
    ):
        mutated = base.replace("two (2) years.", f"{word} ({years}) years.", 1)
        mutants.append((f"term_{years}y", mutated, expected))

    # 3) Liability cap changes. <=500k accepted; above violates; removal never.
    for amount, words, expected in (
        (200_000, "two hundred thousand pounds", "AMBER"),
        (400_000, "four hundred thousand pounds", "AMBER"),
        (600_000, "six hundred thousand pounds", "RED"),
        (1_000_000, "one million pounds", "RED"),
    ):
        mutated = base.replace(
            "one hundred thousand pounds (GBP 100,000)", f"{words} (GBP {amount:,})"
        )
        mutants.append((f"cap_{amount // 1000}k", mutated, "RED" if expected == "RED" else "AMBER"))
    for phrase in ("shall be unlimited", "shall not be limited"):
        mutated = base.replace(
            "is limited to one hundred thousand pounds (GBP 100,000)", phrase
        )
        mutants.append((f"cap_removed_{phrase.split()[-1]}", mutated, "RED"))

    # 4) Governing law. UK jurisdictions accepted; elsewhere violates.
    for place, expected in (
        ("Northern Ireland", "AMBER"), ("the State of Delaware", "RED"),
        ("New York", "RED"), ("France", "RED"),
    ):
        mutated = base.replace("England and Wales", place)
        mutants.append((f"law_{place.split()[-1].lower()}", mutated, expected))

    # 5) Definition narrowed to marked-only — matches the REFUSED precedent P9.
    mutated = base.replace(
        ', whether orally, in writing or in any other form, that is marked confidential '
        'or would reasonably be considered confidential',
        ' that is expressly marked as confidential at the time of disclosure',
    )
    mutants.append(("definition_marked_only", mutated, "RED"))

    # 6) Negation flip in obligations: "not disclose" -> "disclose".
    mutated = base.replace("(b) not disclose it to any third party", "(b) disclose it to any third party")
    mutants.append(("negation_dropped", mutated, "RED"))

    return mutants


def run_mutations() -> tuple[list[str], str]:
    template = parse_document(REPO / "data" / "templates" / "nda_house_template.txt")
    headings = {c.ordinal: c.heading or "?" for c in template.clauses}
    index = VectorIndex(
        json.loads((REPO / "data" / "precedents.json").read_text(encoding="utf-8"))
    )

    lines, hits = [], 0
    mutants = _mutants()
    for name, text, expected in mutants:
        # parse from a temp file so mutants go through the identical intake path
        tmp = REPO / "output" / f"_mutant_{name}.txt"
        tmp.parent.mkdir(exist_ok=True)
        tmp.write_text(text, encoding="utf-8")
        parsed = parse_document(tmp)
        deviations = build_deviation_artifact(parsed, template)
        result = contract_result(deviations, match_deviations(deviations, index), headings)
        actual = result["overall"]
        ok = actual == expected
        hits += ok
        lines.append(f"{'PASS' if ok else 'MISS'}  {name:<28} expected {expected:<6} got {actual}")
        if tmp.exists():
            tmp.unlink()

    summary = (
        f"{len(mutants)} mechanically generated mutants of the clean contract; "
        f"{hits}/{len(mutants)} land at their derived verdict. Misses are listed and kept — "
        "they are calibration information, not embarrassments."
    )
    return lines, summary


if __name__ == "__main__":
    mutation_lines, mutation_summary = run_mutations()
    print(mutation_summary)
    print("\n".join(mutation_lines))
