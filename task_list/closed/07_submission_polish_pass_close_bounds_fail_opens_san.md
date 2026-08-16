---
id: "07"
title: Submission polish pass: close bounds fail-opens, sanitise drafts, evals-gated zip restructure, de-AI language
status: closed
priority: HIGH
type: bug
blocked_by: []
blocks: []
verification_test: contract-triage/tests/test_p3_bounds.py
files:
  - contract-triage/pipeline/**
  - contract-triage/tests/**
  - contract-triage/evals/**
  - contract-triage/scripts/**
  - contract-triage/output/**
  - contract-triage/PLAN.md
  - contract-triage/README.md
  - contract-triage/onepager.html
docs:
  - contract-triage/README.md
baseline_metric:
  source: "review of contract-triage-submission.zip (2026-08-16)"
  field: "bounds fail-open cases on mixed/negated wording"
  baseline_value: "3 wrong 'pass' results (mixed copy counts, negated flow-down, all-info perpetual survival)"
  target: "0 wrong pass results; each case pinned by a test"
created: 2026-08-16
last_updated: 2026-08-16
superseded_by: null
---

# Task 07 — Submission polish pass: close bounds fail-opens, sanitise drafts, evals-gated zip restructure, de-AI language

## In plain English

An external review of the job-application package found three places where the rule layer
wrongly marks a risky contract change as acceptable, one place where a suggested reply to a
counterparty leaks internal negotiation history, and a packaging script that does not run the
full scoring suite before building the archive. It also found the written material reads like
an internal AI build log rather than a candidate submission. This task fixes the rule gaps
with tests, scrubs internal references out of outgoing draft wording, makes the archive
builder run both test suites and produce a reviewer-friendly layout, and rewrites the
reviewer-facing documents in plain professional language.

## What

Five bundles of changes to the contract-triage project:

1. **Bounds rules fail-closed on mixed/negated wording** (`pipeline/p3_matching/bounds.py`):
   archival-copies takes the worst (max) count across ALL matches, not the first; flow-down
   detects negation directly before "bound" ("need not be bound") and returns violation;
   perpetual-survival passes only when the trade-secret mention is restrictive
   ("constituting/only/limited to/solely/for/in respect of"), otherwise fails closed.
2. **Judge escalate flag parsed strictly** (`pipeline/p5_llm_context/judge.py`): only JSON
   true/false or the strings "true"/"false" are accepted; anything else becomes a
   judge_error annotation (deterministic verdict stands) instead of `bool("false") == True`.
3. **Draft replies sanitised** (`pipeline/p5_llm_context/autofill.py`): a deterministic
   post-filter drops sentences containing precedent IDs (P1..P10), the word "precedent",
   internal counterparty names, or ISO dates before the draft reaches the report. Applied
   after the cached model response, so prompts (and cache keys) are unchanged and offline
   replay still works.
4. **Packaging** (`scripts/make_zip.py`): gate on pytest AND `evals/run_evals.py`; remove
   `--skip-tests` and `--include-git`; exclude `task_list/` and the generated build log;
   new layout — presentation files at the archive root (README.md, PLAN.md, RESULTS.md,
   DEMO.html, ONE_PAGER.html, plus WALKTHROUGH.mp4 / ONE_PAGER.pdf when present on disk),
   full project under `poc/`.
5. **Language and drift pass** over README.md, PLAN.md, onepager.html, the report template
   (`p4_prioritisation/report.py`), the results template (`evals/run_evals.py`) and the
   model-bench template (`evals/bench_models.py`): remove em dashes and coined slogans,
   rename "Base"/"Effective triage" to "Initial result"/"Review priority",
   "Second opinion" to "Additional model check", "Honest failure analysis" to
   "Known limitations"; fix the attention metric denominator (findings counted both sides);
   fix stale claims (rapidfuzz/numpy/onepager.pdf in PLAN, order-form + implemented-learning
   claims in the one-pager, "model too small" causal claim in models.md). Regenerate
   `output/`, `evals/results.md`, `evals/models.md`; rebuild the zip; record the new hash.

## Why

The package is a job-application deliverable. The review found: three wordings a counterparty
could realistically use that the rule layer wrongly passes (safety claim "every audit blocker
is fixed" is false until they land); an outgoing draft that names another customer and an
internal precedent ID (confidentiality leak in the very artifact meant to show judgement);
a packaging gate that proves less than the docs claim; and prose whose style undermines the
submission. All are cheap to fix and each fix is pinnable by a test or a regenerated artifact.

## How

**Reuse evidence**

| Claim | Existing owner | Callers/consumers | Evidence |
|---|---|---|---|
| Bounds rules live in one registry; new logic extends existing checkers | `_RULES` dict in bounds.py | `check_bounds` (matcher) | pipeline/p3_matching/bounds.py:142-152 |
| Copies regex exists; only aggregation is wrong (first match wins) | `_COPIES_RE` + `_check_archival_copies` | `check_bounds` | pipeline/p3_matching/bounds.py:101-117 |
| Flow-down regex exists; lacks negation handling | `_FLOW_DOWN_RE` + `_check_flow_down` | `check_bounds` | pipeline/p3_matching/bounds.py:104,120-127 |
| Perpetual-survival passes on any "trade secret" mention | `_check_perpetual_survival` | `check_bounds` | pipeline/p3_matching/bounds.py:130-139 |
| Judge parses escalate with bare bool() | `judge_clause` | `annotate_contract` | pipeline/p5_llm_context/judge.py:78 |
| Draft body built in one place; sanitiser slots after `client.chat(...)` | `draft_reply` | `annotate_contract` | pipeline/p5_llm_context/autofill.py:38-46 |
| Cache keys are hash(model+prompt); prompt text must not change or cached replay breaks | `OllamaClient._cache_path` | e2e cached test's fail-on-network transport | pipeline/p5_llm_context/client.py:58-60; tests/test_e2e_llm_cached.py:15-19 |
| Report labels are plain strings in the renderer | `render_report` | run_pipeline, e2e tests | pipeline/p4_prioritisation/report.py:62-77,100-105 |
| results.md and models.md are generated; edits go in the templates | `_render_results` / bench renderer | run_evals.py / bench_models.py | evals/run_evals.py:193-274; evals/bench_models.py:55-85 |
| Zip builder packages git ls-files under two prefixes | `submission_files` | make_zip main | contract-triage/scripts/make_zip.py:32-44 |
| Old labels are pinned by tests that must be updated with the rename | e2e tests | pytest | tests/test_e2e_llm_cached.py:89-94; tests/test_e2e_deterministic.py:49 |

Approach notes:

- Prompts (`judge._PROMPT`, `autofill._PROMPT`, `known_context`) and every string that feeds
  them (amber pass-reason wording in bounds.py, precedents.json, sample contracts, template)
  are frozen: changing any of them invalidates the committed response cache and the
  fail-on-network e2e test cannot regenerate it. The sanitiser therefore runs on the model's
  OUTPUT; violation-reason wording may change freely (violations are never drafted or judged).
- The sanitiser gets the internal counterparty names from `data/precedents.json` via
  `run_pipeline` → `annotate_contract` → `draft_reply` (threaded parameter), so no second
  place hard-codes them.
- Regenerating `output/` uses the committed cache: `python pipeline/run_pipeline.py --llm`.

## Invariants and recovery

| Concern | Producer / owner | Consumer | Representation | Survives restart? |
|---|---|---|---|---|
| Cached LLM responses | fixtures/llm_receipts/*.json keyed sha256(model\x00prompt) (client.py:58-60) | OllamaClient.chat (client.py:65-67) | JSON {model,prompt,response} | yes, committed files; invariant: prompt-building strings unchanged |
| Draft annotations | autofill.draft_reply (autofill.py:25-46) | report.render_report; output/05_annotations/*.json | dict {ordinal,kind,escalated_to,body} | regenerated per run from cache |
| Queue + report | run_pipeline.run (run_pipeline.py:75-79) | reviewer opens DEMO.html | queue.json + queue_report.html | regenerated; committed copies updated this task |
| Zip layout | scripts/make_zip.py | external reviewer | root presentation files + poc/ tree | rebuilt on demand; sha256 printed |

- **Source of truth:** git-tracked files; `output/` and `evals/results.md`/`models.md` are
  regenerated artifacts and are re-committed after regeneration.
- **Process/thread boundary:** none (single-process batch pipeline).
- **Failure after each state transition:** pipeline writes per-stage JSON; a crash mid-run
  leaves stale files that the next full run overwrites. Zip build is atomic-enough (single
  ZipFile write; a failed build leaves a truncated zip that the next run replaces).
- **Fresh-deployment path:** unzip → `cd poc` → `pip install -r pipeline/requirements.txt` →
  `python pipeline/run_pipeline.py --llm` (replays from committed cache) →
  `python evals/run_evals.py` → `python -m pytest tests/`.
- **Backward compatibility:** annotation dict shape and queue.json schema unchanged;
  `second_opinion` JSON key kept (only display labels change).

## Verification

- **Contract tests** (each red-first against the current code):
  - test_p3_bounds.py: `check_bounds({"archival_copies_max": 1}, "one archival copy and 99
    backup copies")` → violation (Boundary: many matches; worst-of aggregation);
    `check_bounds({"flow_down_required": True}, "Representatives need not be bound by
    obligations no less protective…")` → violation (Inverse: negated protective wording);
    `check_bounds({"perpetual_survival_scope": "trade secrets only"}, "All Confidential
    Information, including trade secrets, survives in perpetuity")` → violation (superset
    scope); existing pass/violation/unparseable cases stay green (regression).
  - test_p5_llm.py: judge response `{"escalate": "false"}` → None (no escalation) and
    `{"escalate": "yes"}` → judge_error; draft sanitiser: body containing "P4 (Caledonia
    Systems Ltd, 2024-09-15)" sentence → sentence removed, no `P\d+`/internal name/ISO date
    in any draft body; empty-after-scrub falls back to a generic acceptance sentence.
  - test_e2e_llm_cached.py: report asserts new labels ("Initial result:", "Review
    priority:", "Additional model check → RED"); drafts for globex contain no internal
    references (cross-check over regenerated output path).
- **Before/after on the symptom:** baseline = 3 fail-open passes + 1 leaking draft +
  zip gated on pytest only; after = 0 fail-open (tests above), globex clause-10 draft free of
  P4/Caledonia, `make_zip.py` refuses to package when run_evals exits non-zero, archive root
  = README/PLAN/RESULTS/DEMO/ONE_PAGER + poc/, no task_list/ or BUILD_LOG.md entries.
- Full suite green (`python -m pytest tests/ -q`, 155+ tests) and `python evals/run_evals.py`
  exit 0 before rebuilding the zip; new sha256 recorded in Receipts.

## Receipts

| field | value |
|---|---|
| closing commit | 78c22c0 |
| files changed | 44 (bounds.py, judge.py, autofill.py, annotate.py, run_pipeline.py, report.py, rollup.py, make_zip.py, prune_llm_cache.py, run_evals.py, bench_models.py, mutate.py, PLAN.md, README.md, onepager.html, 5 test files + new test_make_zip.py, regenerated output/ + results.md + models.md, fixtures/llm_receipts -> fixtures/llm_cache rename) |
| test | 173 passed (was 155; +18: 6 bounds, 8 judge/sanitiser, 5 make_zip/e2e, minus renames). All new tests confirmed red-first against the pre-change code (11 failures reproduced, then green). Clean-extraction smoke test: unzip to temp, 173 pass + run_evals exit 0 from poc/. |
| before / after | Before: 3 fail-open bounds passes (mixed copies / negated flow-down / all-info survival), globex clause-10 draft leaked "P4 (Caledonia Systems Ltd, 2024-09-15)", zip gated on pytest only, archive carried task_list + BUILD_LOG, attention metric 9/59. After: all 3 cases violation (test-pinned), all drafts free of precedent IDs/internal names/dates (e2e-pinned), zip gated on pytest AND evals with presentation-root + poc/ layout, no task history in archive, attention metric 9/61. Old zip sha256 6129CE...52C2 (165,903 B); new zip sha256 d28d33a64ffe76012b73c1bf65554350a69deb5899a70c6c24aa506c37366182 (230,046 B, incl. ONE_PAGER.pdf). |
| result | Shipped. All review blockers addressed except the walkthrough video (needs a human screen capture). |

Notes / caveats / follow-ups:

- WALKTHROUGH.mp4 cannot be produced by this pass (screen capture needs a human); the zip
  builder picks it up automatically from the repo top level once it exists, then rebuild
  with `python scripts/make_zip.py` (new hash will print).
- ONE_PAGER.pdf is generated from onepager.html via headless Edge and is git-ignored;
  regenerate with: msedge --headless --print-to-pdf=ONE_PAGER.pdf onepager.html.
- Prompt strings and amber pass-reason wording were deliberately left byte-identical so the
  committed model-response cache (fixtures/llm_cache) still replays offline; the draft
  sanitiser runs on model OUTPUT for the same reason.
- PLAN.md is 3,360 words including diagrams/tables (prose roughly halved from 4,392);
  README.md 1,782 including the captured run. Further cuts would drop content, not padding.
