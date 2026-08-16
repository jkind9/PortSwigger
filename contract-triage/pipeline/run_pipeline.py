"""Orchestrator: p1 -> p2 -> p3 -> p4 (+ p5 with --llm) over a contracts folder.

Each stage writes its artifact under output/ so every intermediate is a file a
reviewer can open. Deterministic by default; --llm adds the raise-only
model check and draft replies from a small local model via Ollama.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from pipeline.p1_parsing import parse_document
from pipeline.p2_deviation import build_deviation_artifact
from pipeline.p3_matching import VectorIndex, match_deviations
from pipeline.p4_prioritisation import build_queue, contract_result, render_report


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def run(
    data_dir: Path,
    out_dir: Path,
    llm: bool = False,
    model: str = "gpt-oss:20b",
    cache_dir: Path | None = None,
    transport=None,
) -> dict:
    template = parse_document(data_dir / "templates" / "nda_house_template.txt")
    template_headings = {c.ordinal: c.heading or "?" for c in template.clauses}
    precedents = json.loads((data_dir / "precedents.json").read_text(encoding="utf-8"))
    index = VectorIndex(precedents)

    folder = data_dir / "sample_contracts"
    contracts = sorted(p for pattern in ("*.txt", "*.docx") for p in folder.glob(pattern))
    if not contracts:
        raise FileNotFoundError(f"no .txt/.docx contracts found in {folder}")

    results = []
    annotations: dict[str, list[dict]] = {}
    for path in contracts:
        parsed = parse_document(path)
        _write_json(out_dir / "01_parsed" / f"{path.stem}.json", parsed.to_dict())

        deviations = build_deviation_artifact(parsed, template)
        _write_json(out_dir / "02_deviations" / f"{path.stem}.json", deviations)

        matches = match_deviations(deviations, index)
        _write_json(out_dir / "03_matches" / f"{path.stem}.json", matches)

        result = contract_result(deviations, matches, template_headings)

        if llm:
            from pipeline.p5_llm_context import annotate_contract

            anns = annotate_contract(
                result, template, model=model, cache_dir=cache_dir, transport=transport,
                internal_names=tuple(
                    p["counterparty"] for p in precedents if p.get("counterparty")
                ),
            )
            annotations[result["contract"]] = anns
            _write_json(out_dir / "05_annotations" / f"{path.stem}.json", {"annotations": anns})
            escalations = [a["escalated_to"] for a in anns if a["kind"] == "escalation"]
            if escalations:
                result["second_opinion"] = max(
                    escalations, key=lambda r: {"AMBER": 1, "RED": 2}[r]
                )
        results.append(result)

    queue = build_queue(results)
    _write_json(out_dir / "queue.json", queue)
    (out_dir / "queue_report.html").write_text(
        render_report(queue, results, annotations), encoding="utf-8"
    )
    return queue


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Contract triage pipeline")
    ap.add_argument("--data", type=Path, default=REPO / "data")
    ap.add_argument("--out", type=Path, default=REPO / "output")
    ap.add_argument("--llm", action="store_true", help="add local-model judge + draft replies")
    ap.add_argument("--model", default="gpt-oss:20b", help="Ollama model name")
    ap.add_argument(
        "--cache-dir", type=Path, default=None,
        help="LLM response cache. Default: the committed synthetic-demo responses "
        "(fixtures/llm_cache). Point this OUTSIDE the repo for real contracts; "
        "cached prompts contain contract text.",
    )
    args = ap.parse_args(argv)

    queue = run(args.data, args.out, llm=args.llm, model=args.model, cache_dir=args.cache_dir)
    for row in queue["queue"]:
        second = f"  [model check raised to {row['second_opinion']}]" if row.get("second_opinion") else ""
        print(f"#{row['position']}  {row['overall']:<6}{second} {row['contract']}")
        for reason in row["reasons"]:
            print(f"     - {reason}")
    print(f"\nreport: {args.out / 'queue_report.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
