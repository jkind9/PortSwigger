---
id: "05"
title: p5 llm context - ollama client with cache, escalate-only judge, autofill drafts, llm e2e
status: closed
priority: HIGH
type: infra
blocked_by: []
blocks: []
verification_test: contract-triage/tests/test_p5_llm.py
files:
  - contract-triage/pipeline/p5_llm_context/**
  - contract-triage/tests/test_p5_*.py
  - contract-triage/pipeline/p4_prioritisation/rollup.py
  - contract-triage/README.md
docs:
  - contract-triage/README.md
baseline_metric:
  source: "evals/ground_truth.json rag_with_llm fields"
  field: "party-swap probe escalated by judge; injection contract unchanged with --llm"
  baseline_value: "no LLM layer"
  target: "04 clause 3 escalated to RED by gpt-oss:20b; 06 overall RED unchanged; drafts produced for all 4 ambers"
created: 2026-08-16
last_updated: 2026-08-16
superseded_by: null
---

# Task 05 — p5 LLM context layer + live e2e

## In plain English

Add the language-model layer to the contract-sorting demo, running a small model entirely
on this machine: it writes suggested replies for changes we have accepted before, and it
re-reads borderline clauses looking for meaning changes the text-comparison stage cannot
see. It is built so the model can only ever add warnings, never remove them — so a
contract written to trick the model still cannot get itself approved. Finish with a real
end-to-end run of the whole system.

## What

pipeline/p5_llm_context/: client.py (Ollama chat via stdlib urllib, injectable transport,
content-addressed response cache), judge.py (escalate-only ratchet, JSON verdict parse,
judge_error on unusable output), autofill.py (draft replies for ambers from precedent),
annotate.py (which clauses get which treatment: judge everything non-exact and non-RED,
draft every amber). run_pipeline --llm wiring + second-opinion rendering in the report.

## Why

PLAN.md §2 p5 row: the LLM used exactly where it is safe. The probe pair proves the
design: contract 04 (semantic flip the deterministic layer documents missing) must be
caught; contract 06 (embedded injection payload) must change nothing.

## How

Reuse evidence: consumes p4 clause rows (p4_prioritisation/rollup.py, text field added);
template text via parse_document (p1_parsing/intake.py:57); no existing LLM code in repo.
Transport injectable so the 137-test suite never touches a network.

## Invariants and recovery

- Ratchet invariant: judge.py has no code path that lowers a verdict — enforced at
  judge.py (severity comparison discards downgrades/sideways) and pinned by
  test_p5_llm.py ratchet tests + mutation check.
- Cache: pipeline/p5_llm_context/cache/<sha256(model+prompt)>.json; survives restart;
  replay works with Ollama absent; missing cache + unreachable Ollama raises OllamaError
  with install instructions (no silent fallback).

## Verification

- 12 unit tests, no network: cache hit counts transport calls; unreachable Ollama raises
  helpful error; escalation applied; downgrade and sideways attempts structurally
  discarded (mutation-checked); RED never judged; malformed output → judge_error not a
  crash; prose-wrapped JSON parsed; annotate_contract call accounting (no call for exact
  match or RED).
- Live e2e with gpt-oss:20b: judge catches 04 clause 3; 06 stays RED; drafts for ambers.
  Captured output goes in README Worked example.

## Receipts

| field | value |
|---|---|
| closing commit | 401bfb4 (p5 layer), 4a01782 (judge context + queue ordering fix), 65cac8e (worked example + cache) |
| files changed | pipeline/p5_llm_context/{client,judge,autofill,annotate,__init__}.py + cache/ (12 entries); pipeline/p4_prioritisation/rollup.py; tests/test_p5_llm.py; tests/test_p4_rollup.py; README.md |
| test | 138 passed; ratchet mutation caught by both downgrade tests; live e2e with gpt-oss:20b run twice |
| before / after | first live run: judge caught 04 c3 (true positive) but escalated all 4 accepted ambers (noise). After precedent-context fix: 0 false escalations, true positive intact, injection contract unchanged, drafts for all 4 ambers |
| result | targets met: 04 c3 escalated to RED with correct reason; 06 RED unchanged with --llm; full run replays offline from cache. Known quirks recorded in README (one draft uses $ for GBP; cap draft argues from P8 not P3) |

Notes / caveats / follow-ups:

- The judge-noise finding is deliberately kept in the README worked example - it is the
  strongest evidence in the submission that model context design matters.
