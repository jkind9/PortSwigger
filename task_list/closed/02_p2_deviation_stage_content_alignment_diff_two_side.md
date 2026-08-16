---
id: "02"
title: p2 deviation stage - content alignment, diff, two-sided coverage, green preconditions
status: closed
priority: HIGH
type: infra
blocked_by: []
blocks: []
verification_test: contract-triage/tests/test_p2_alignment.py, test_p2_diff.py, test_p2_coverage.py
files:
  - contract-triage/pipeline/p2_deviation/**
  - contract-triage/tests/test_p2_*.py
  - contract-triage/pipeline/requirements.txt
docs:
  - contract-triage/README.md
baseline_metric:
  source: "evals/ground_truth.json"
  field: "planted wording deviations detected (contracts 02/03/05/06); false greens on them"
  baseline_value: "0 detected (stage did not exist); false-green undefined"
  target: "all planted wording deviations detected; 0 false greens; contract 05 missing clause surfaces RED"
created: 2026-08-16
last_updated: 2026-08-16
superseded_by: null
---

# Task 02 — p2 deviation stage: content alignment, diff, two-sided coverage, green preconditions

(Recreated in closed/: the original open/ file went missing during an IDE reorganisation
between 11:19 and 11:27 — content restored from the working session, receipts filled at
close as normal. The journal has no move entry for the loss; this note is the audit trail.)

## In plain English

Build the comparison stage of the contract-sorting demo: line each incoming clause up
with its counterpart in our standard document (matching by what the clause says, not its
number), decide which clauses genuinely changed and which only differ cosmetically, check
both directions so a deleted clause is a finding, and produce the single yes/no answer to
"is this contract safe to fast-track", saying no whenever anything is uncertain.

## What

pipeline/p2_deviation/: alignment.py (heading-weighted content alignment, greedy
best-match, autojunk disabled), diff.py (exact-after-normalise, then cosmetic-vs-deviation
via similarity floor + tripwire on digits/number-words/negations/modals), coverage.py
(two-sided coverage + green_preconditions conjunction + README artifact shape).

## Why

The engine (PLAN.md §2) and the stage where false GREENs are born — detection, not verdict
assignment, is the safety-critical step. Ground truth plants its hardest cases here.

## How

Reuse evidence: normalise() (p1_parsing/normalise.py:26) is the comparison lens applied to
both sides; ParsedDocument/Clause/Anomaly (p1_parsing/canonical.py) consumed as-is; the
template parses with the same parse_document (p1_parsing/intake.py:57) — no separate loader.

## Invariants and recovery

invariants n/a: pure functions over p1 output, no state, single process.

## Verification

- 30 new tests (73 total): exact alignment mapping for renumbered contract 05
  ({1:1..4:4, 5:6..9:10}); missing template clause (5,) reported; novel clause 11 stays
  unmatched; tripwire unit tests (digits, number words, negations, modals trip; ordinary
  words don't); term change forced to deviation at similarity ≥0.95 while upon→on stays
  cosmetic at the same similarity; green preconditions flipped one at a time (deviation /
  unmatched / missing / anomaly / unknown doc type each close the gate); artifact shape
  pinned to the README contract.
- Mutation check: tripwire disabled → exactly the 2 tests written for it failed; restored.

## Receipts

| field | value |
|---|---|
| closing commit | 9b7053b (contract-triage repo) |
| files changed | pipeline/p2_deviation/{alignment,diff,coverage,__init__}.py; tests/test_p2_{alignment,diff,coverage}.py; data/sample_contracts/04 (probe redesign); evals/ground_truth.json; README.md; PLAN.md |
| test | 73 passed total (30 new for p2); tripwire-disable mutation caught by the 2 tests written for it |
| before / after | 0 deviations detectable → ground-truth wording deviations detected on 02/03/05/06 with 0 false greens; contract 05 missing clause surfaces; contract 01 green_preconditions_met true |
| result | detection layer live. Findings: (1) crude 2-word party swap in a short clause IS caught by char similarity — probe 04 redesigned to a single-word swap (0.985 sim) so the blind-spot demo stays honest; (2) char-ratio alignment could not separate rewritten-liability from novel clause (0.371 vs 0.376) — fixed with heading-weighted scoring + autojunk=False (0.754 vs 0.407) |

Notes / caveats / follow-ups:

- COSMETIC_FLOOR=0.95 and ALIGN_FLOOR=0.5 are calibrated on this template's clause lengths;
  the evals threshold-sensitivity sweep must cover both.
