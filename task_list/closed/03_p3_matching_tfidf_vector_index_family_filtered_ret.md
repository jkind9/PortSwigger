---
id: "03"
title: p3 matching - tfidf vector index, family-filtered retrieval, bounds rules
status: closed
priority: HIGH
type: infra
blocked_by: []
blocks: []
verification_test: contract-triage/tests/test_p3_bounds.py, test_p3_matching.py
files:
  - contract-triage/pipeline/p3_matching/**
  - contract-triage/tests/test_p3_*.py
docs:
  - contract-triage/README.md
baseline_metric:
  source: "evals/ground_truth.json"
  field: "expected_precedent cited for planted known deviations; unlimited-liability trap lands RED not AMBER"
  baseline_value: "no matching exists"
  target: "known deviations AMBER with correct family; trap RED via bounds override; refused precedent (P9) lands RED with citation"
created: 2026-08-16
last_updated: 2026-08-16
superseded_by: null
---

# Task 03 — p3 matching: vector index, family-filtered retrieval, bounds rules

## In plain English

Build the memory stage of the contract-sorting demo: when a clause has changed, look up
whether we have negotiated that same change before, and whether what the other side wants
falls inside limits we have accepted in the past. Finding a similar past case is never
enough on its own — a written rule check decides, and anything the rules cannot read is
sent to a human rather than assumed safe.

## What

pipeline/p3_matching/: tfidf.py (stdlib term-frequency vectors + cosine — the POC
implementation behind the VectorIndex interface; a neural embedding model is a drop-in),
vector_index.py (build from precedents, query with hard clause-family filter, top-k),
bounds.py (rule registry per bound key: term years, GBP caps incl. removal detection,
allowed jurisdictions, refused-precedent asks; unknown keys and unparseable deltas fail
closed), matcher.py (deviation artifact -> matches artifact per README schema, templated
suggested responses, novelty floor).

## Why

PLAN.md §3: retrieval proposes, rules dispose. The trap case (unlimited liability
textually near an accepted cap raise) exists to prove similarity is never the verdict.

## How

Reuse evidence: consumes p2's artifact delta strings (p2_deviation/coverage.py rows);
precedents from data/precedents.json (bounds fields added in commit 694f0f8); normalise()
reused for tokenisation (p1_parsing/normalise.py:26). No existing retrieval code in repo.

## Invariants and recovery

invariants n/a: pure functions, index rebuilt per run from precedents.json, no state.

## Verification

- Bounds unit tests: cap extraction incl. "unlimited"/"no cap" detection → violation;
  term word/digit year extraction; jurisdiction allow-list; refuse-type precedent → RED;
  unknown bound key → unparseable (fail closed); empty bounds → pass.
- Retrieval tests: family hard filter (liability deviation never retrieves term
  precedent); known deviations retrieve their expected precedent in top-3; empty family →
  novel.
- End-to-end trap: contract 03 clause 7 ranks P3/P8 by similarity yet lands RED via
  cap_removal; contract 05 clause 2 lands RED citing P9 (refused), never AMBER.
- Mutation check before commit.

## Receipts

| field | value |
|---|---|
| closing commit | d51eef2 (contract-triage repo) |
| files changed | pipeline/p3_matching/{tfidf,vector_index,bounds,matcher,__init__}.py; pipeline/p2_deviation/coverage.py (text field added to rows); tests/test_p3_{bounds,matching}.py |
| test | 107 passed total (34 new for p3); absolute-check mutation caught by the refused-precedent test |
| before / after | no matching -> Globex 3 known deviations AMBER with citations; trap (unlimited liability) RED via cap_removal despite liability-family retrieval; marked-only definition RED citing P9 refusal; injection clause novel RED |
| result | retrieve-then-rules live. Design fix mid-build: bounds verify the RESULTING clause text (carries units/context), retrieval queries the focused delta - edit tokens alone were unparseable ("three (3)" without "years"). Trap protected by two independent paths (top-1 bounds AND family-wide absolutes) |

Notes / caveats / follow-ups:

- NOVELTY_FLOOR=0.05 is nearly-nominal: family filtering does the real novelty work in
  this library; the threshold-sensitivity sweep should confirm nothing changes 0.01-0.3.
