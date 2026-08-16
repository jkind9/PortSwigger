---
id: "04"
title: p4 prioritisation + pipeline orchestrator - rollup, queue report, run_pipeline, deterministic e2e
status: closed
priority: HIGH
type: infra
blocked_by: []
blocks: []
verification_test: contract-triage/tests/test_p4_rollup.py, test_e2e_deterministic.py
files:
  - contract-triage/pipeline/p4_prioritisation/**
  - contract-triage/pipeline/run_pipeline.py
  - contract-triage/tests/test_p4_*.py
  - contract-triage/tests/test_e2e_*.py
docs:
  - contract-triage/README.md
baseline_metric:
  source: "evals/ground_truth.json expected_overall per contract"
  field: "contracts landing at their expected overall verdict via the full pipeline"
  baseline_value: "0/6 (no rollup/orchestrator)"
  target: "6/6 (01 GREEN, 02 AMBER, 03 RED, 04 GREEN deterministic, 05 RED, 06 RED)"
created: 2026-08-16
last_updated: 2026-08-16
superseded_by: null
---

# Task 04 — p4 prioritisation + orchestrator

## In plain English

Build the final deterministic stage and the runner: combine each contract's clause
verdicts into one overall colour (worst clause wins, and anything uncertain refuses to be
green), sort the whole batch so the most dangerous contract is at the top, and write both
a machine-readable queue and the web page a lawyer would open on Monday morning. The
runner executes every stage in order over the sample contracts and saves each stage's
output as a file you can open.

## What

pipeline/p4_prioritisation/: rollup.py (clause verdict assembly incl. missing/unmatched
clause findings, overall RAG, risk-weighted amber ordering), report.py (queue.json shape +
self-contained queue_report.html with per-contract expanders and a second-opinion column
when p5 annotations exist). pipeline/run_pipeline.py: p1→p4 (+p5 with --llm) over
data/sample_contracts, artifacts per README paths.

## Why

The queue is the deliverable answering the brief's stated pain ("the queue is longer than
the day"); the deterministic e2e test is the first whole-system claim check against
ground_truth.json expected_overall.

## How

Reuse evidence: consumes p2 artifact (p2_deviation/coverage.py) and p3 artifact
(p3_matching/matcher.py) shapes pinned by their tests; parse_document
(p1_parsing/intake.py:57) for template headings. No existing report/rollup code.

## Invariants and recovery

invariants n/a: pure functions + file writes under output/, regenerated every run.

## Verification

- Rollup unit tests: any RED clause → contract RED; ambers only → AMBER; all
  match/cosmetic + preconditions → GREEN; anomalies with clean clauses → AMBER (fail
  closed); missing template clause and unmatched contract clause each produce RED finding
  rows; amber ordering follows risk weights (liability outranks notices).
- Deterministic e2e: run_pipeline over the six samples → queue.json overall verdicts
  exactly {01 GREEN, 02 AMBER, 03 RED, 04 GREEN, 05 RED, 06 RED}; stage artifact files
  exist for every contract; queue order RED block first.
- Mutation check before commit.

## Receipts

| field | value |
|---|---|
| closing commit | (p4 commit, see git log: feat(p4) rollup + orchestrator) |
| files changed | pipeline/p4_prioritisation/{rollup,report,__init__}.py; pipeline/run_pipeline.py; tests/test_p4_rollup.py; tests/test_e2e_deterministic.py |
| test | 125 passed total (18 new); e2e asserts all six ground-truth overall verdicts, artifact presence per stage, deterministic rerun |
| before / after | 0/6 -> 6/6 contracts at expected overall (01 GREEN, 02 AMBER, 03 RED, 04 GREEN det-miss, 05 RED, 06 RED); queue orders RED->AMBER->GREEN with liability ambers first |
| result | full deterministic pipeline runs end-to-end offline; queue.json + queue_report.html produced. Honest detail: Globex cap deviation top-1 matched P8 not P3 (bounds still pass) - amber-precision eval will report it |

Notes / caveats / follow-ups:

- report HTML is intentionally simple; second-opinion column renders only with --llm.
