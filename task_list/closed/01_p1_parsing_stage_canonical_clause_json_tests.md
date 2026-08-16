---
id: "01"
title: p1 parsing stage - canonical clause JSON + tests
status: closed
priority: MED
type: infra
blocked_by: []
blocks: ["02"]
verification_test: contract-triage/tests/test_p1_normalise.py, test_p1_segment.py, test_p1_intake.py
files:
  - contract-triage/pipeline/__init__.py
  - contract-triage/pipeline/p1_parsing/**
  - contract-triage/pipeline/p2_deviation/__init__.py
  - contract-triage/pipeline/p3_matching/__init__.py
  - contract-triage/pipeline/p4_prioritisation/__init__.py
  - contract-triage/pipeline/p5_llm_context/**
  - contract-triage/pipeline/requirements.txt
  - contract-triage/tests/test_p1_*.py
  - contract-triage/conftest.py
  - contract-triage/.gitignore
docs:
  - contract-triage/README.md
baseline_metric:
  source: "evals/ground_truth.json expected clause counts"
  field: "samples parsing to expected clause counts with zero anomalies on clean docs"
  baseline_value: "0/6 (no parser existed)"
  target: "6/6"
created: 2026-08-16
last_updated: 2026-08-16
superseded_by: null
---

# Task 01 — p1 parsing stage: canonical clause JSON + tests

## In plain English

Build the first stage of the contract-sorting demo: the part that reads a contract file
and turns it into a clean list of numbered clauses that the rest of the system works on.
It must also notice when a document looks wrong — clauses out of order, empty, or a type
of document it does not recognise — and record that suspicion rather than hide it, because
anything suspicious must never be fast-tracked. Done with thorough tests, including
deliberately breaking the code twice to prove the tests catch it.

## What

`pipeline/p1_parsing/`: `canonical.py` (ParsedDocument/Clause/Anomaly schema + ParseError),
`normalise.py` (comparison-lens text normalisation, case-preserving), `segment.py` (clause
marker regex, heading split, ordinal anomaly detection), `intake.py` (.txt/.docx loading,
doc-type heuristic, counterparty extraction, parse_document orchestrator). Plus scaffold
`__init__.py` for p2–p5, repo `conftest.py`, `.gitignore`, `pipeline/requirements.txt`.

## Why

Every later stage consumes p1's canonical clause JSON (README documents the contract).
Parse and alignment failures are where false GREENs are born (PLAN.md §1 principle 1), so
anomaly recording here is the first GREEN precondition. Blocks task 02 (p2 diff).

## How

**Reuse evidence**

| Claim | Existing owner | Callers/consumers | Evidence |
|---|---|---|---|
| No prior parsing code in repo — greenfield stage | n/a | p2 will consume ParsedDocument | repo contained only data/ + evals/ + PLAN.md before commit 77104f3 |

Approach: anomalies are data (recorded on the document, never swallowed) vs ParseError for
unusable files; normalise preserves case because defined terms are case-sensitive; .docx
import is lazy with a loud ImportError; injection payloads must survive parsing verbatim so
downstream stages can flag them.

## Invariants and recovery

invariants n/a: pure functions over files, no state, single process, nothing deployed.

## Verification

- **Contract tests:** 43 tests in tests/test_p1_*.py. Exact-value assertions (exact Clause
  tuples, exact anomaly codes/details, exact normalised strings) and raising paths
  (TypeError on non-str, ParseError on empty/no-clauses/unsupported-extension,
  FileNotFoundError propagates). Boundary cases: mid-line "100,000." must not split; "1.1"
  sub-numbering must not split; renumbered contract 05 parses clean (deletion detection is
  p2's job); injection payload in contract 06 preserved verbatim.
- **Rigour:** mutation-checked — added .lower() to normalise (5 tests failed, incl. the
  case-preservation test written for it) and removed the ^ anchor from the marker regex
  (mid-line-split test failed). Both reverted; 43 green. Noted: golden-count tests survived
  the anchor mutation by luck (samples have parens after digits) — the synthetic
  single-behaviour tests carried the catch, which is why both kinds exist.
- **Before/after:** 0/6 → 6/6 samples parsing to expected clause counts; clean samples
  parse with zero anomalies.

## Receipts

| field | value |
|---|---|
| closing commit | 77104f3 (p1 + tests), cc00a95 (README I/O contracts) — contract-triage repo |
| files changed | pipeline/p1_parsing/{canonical,normalise,segment,intake,__init__}.py; tests/test_p1_{normalise,segment,intake}.py; conftest.py; requirements.txt; p2–p5 scaffolds; README.md |
| test | 43 passed (pytest tests/, 0.07s); mutation check: 2 deliberate breaks, both caught, reverted |
| before / after | no parser → 6/6 samples at expected clause counts; 01_acme parses with anomalies == () |
| result | canonical clause JSON contract live and documented in README; p2 unblocked |

Notes / caveats / follow-ups:

- .docx path is code-complete but untested against a real .docx (samples are .txt);
  add a docx fixture when PDF/docx intake is exercised, or before claiming docx support
  in the submission README.
- Golden tests pin headings/counts for all 6 samples — any segmentation change fails
  loudly there first.
