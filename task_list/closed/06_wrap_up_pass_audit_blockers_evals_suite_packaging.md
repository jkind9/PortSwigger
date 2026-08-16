---
id: "06"
title: wrap-up pass - audit blockers, evals suite, packaging
status: closed
priority: MED
type: infra
blocked_by: []
blocks: []
verification_test: ""
files:
  - task_list/README.md
docs:
  - contract-triage/README.md
baseline_metric:
  source: ""
  field: ""
  baseline_value: ""
  target: ""
created: 2026-08-16
last_updated: 2026-08-16
superseded_by: null
---

# Task 06 — wrap-up pass: audit blockers, evals suite, packaging

## In plain English

Final pass before the job-application zip is built, driven by an external audit of the
finished pipeline. Fix the places where the system contradicts itself or its own
documentation (a suggested reply that argues against the verdict; safety rules that
quietly always pass; documentation describing a fancier engine than the one built), add
the promised measurement tools that score the system against the answer key, and then
build the zip containing the code, the task history, and the reviewer-facing documents.

## What

(1) direction-aware precedent retrieval so cap-raise deviations cite the cap-raise
precedent; (2) real implementations for the three informational bounds rules; (3) legal
vs deterministic vs with-LLM split in ground truth so the known false green is reported,
not redefined; (4) evals/run_evals.py + mutate.py + results.md + models.md; (5) cached-LLM
e2e test proving offline replay with no network; (6) README/PLAN aligned to the actual
TF-IDF implementation; (7) report label fixes (base vs effective severity, suggested
reply); (8) LLM receipts moved to fixtures with a runtime cache flag; (9) zip builder
including task_list + build log, excluding caches and .git.

## Why

Audit blockers 1-6: the contradiction in the queue report undermines the core value
claim; missing evals contradict the role's measurement emphasis; fail-open bounds
contradict the fail-closed design; doc drift reads as overclaiming.

## How

Reuse evidence: all changes extend existing owners — matcher.py (retrieval/verdicts),
bounds.py (_RULES registry), coverage.py (artifact rows), report.py, run_pipeline.py,
ground_truth.json. No new subsystems except evals/ scripts, which consume existing
pipeline functions directly.

## Invariants and recovery

- Ratchet invariant unchanged (judge.py) — no wrap-up change touches verdict authority.
- LLM receipts: fixtures/llm_receipts/ committed (synthetic demo only, prompts contain
  contract text by design); runtime --cache-dir for real inputs, default outside repo
  concerns documented in README.

## Verification

- All existing tests stay green; new tests: direction-aware retrieval (Globex c7 cites
  P3, mutation of direction logic caught), three bounds rules x pass/violation/
  unparseable, cached-LLM e2e with a transport that raises on any network attempt,
  report label assertions.
- run_evals.py output reviewed against ground truth by hand once; mutation set catch
  rate reported in results.md.

## Receipts

| field | value |
|---|---|
| closing commit | ab3bdcd (+ this close); repo restructured to PortSwigger root with contract-triage history merged |
| files changed | matcher.py + precedents.json (direction-aware retrieval); bounds.py (3 rules implemented); ground_truth.json (legal/det/with-llm split); evals/{run_evals,mutate,bench_models}.py + results.md + models.md; tests/test_e2e_llm_cached.py; autofill.py + annotate.py (policy-decides-model-words); report.py (base/effective labels); fixtures/llm_receipts (pruned to 15); onepager.html; scripts/{make_zip,prune_receipts}.py; README/PLAN alignment |
| test | 155 passed; evals exit 0: 6/6 det + 6/6 with-llm, 0 false greens vs wording, 1 vs legal (the documented probe), 5/5 precedent citations, 25/26 mutants, judge noise 0 |
| before / after | audit blockers: cap draft contradicted verdict -> accepts GBP 250,000 citing P3; 3 bounds fail-open -> fail-closed with tests; promised evals absent -> built and green; ground truth relabelled miss -> reported as false green vs legal truth; docs described embeddings -> describe stdlib reality |
| result | submission zip builds (tracked contract-triage + task_list + BUILD_LOG.md, JD/.git/caches excluded, sha256 printed, test-gated). Remaining human steps: record the 60-90s walkthrough video (drop it in contract-triage/ and rebuild zip), decide whether .git ships (--include-git; exposes author email), and print onepager.html to PDF if a PDF is preferred |

Notes / caveats / follow-ups:

- llama3:8b bench shows the judge_error path working in the wild (unusable JSON -> verdict stands).
- negation_dropped mutant lands AMBER not RED (mis-ranked, never green) - kept as honest calibration data in results.md.
