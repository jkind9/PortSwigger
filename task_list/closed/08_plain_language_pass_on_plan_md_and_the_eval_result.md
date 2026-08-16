---
id: "08"
title: Plain-language pass on PLAN.md and the eval results report
status: closed
priority: MED
type: infra
blocked_by: []
blocks: []
verification_test: ""
files:
  - contract-triage/PLAN.md
  - contract-triage/evals/run_evals.py
  - contract-triage/evals/mutate.py
  - contract-triage/evals/results.md
docs:
  - contract-triage/PLAN.md
baseline_metric:
  source: ""
  field: ""
  baseline_value: ""
  target: ""
created: 2026-08-16
last_updated: 2026-08-16
superseded_by: null
---

# Task 08 — Plain-language pass on PLAN.md and the eval results report

## In plain English

The written report and the results page that go out with the contract-review demo still read
like internal engineering notes: dense sentences, invented shorthand, and a data diagram
listing every database field. The reader is a hiring reviewer, not a teammate. This task
rewrites both documents in plain client-facing language, replaces the data diagram with a
simple picture plus one-line descriptions, and rebuilds the submission package.

## What

Rewrite `contract-triage/PLAN.md` (prose, flowchart labels, and the §4 data model — now a
small mermaid ER diagram plus a plain-English table instead of a field dump). Rewrite the
report template inside `evals/run_evals.py` (and the one summary string in `evals/mutate.py`)
so the regenerated `evals/results.md` reads plainly too. Regenerate results, rebuild the zip.
No behavior changes — only report text.

## Why

User feedback: "the plan and the results still read complex and AI like… think of them like
client facing reports not internal code memos". `results.md` is generated, so editing the
generated file alone would be overwritten by the next eval run — the wording lives in
`run_evals.py`.

## How

**Reuse evidence**

| Claim | Existing owner | Callers/consumers | Evidence |
|---|---|---|---|
| results.md is generated; prose lives in a template | `evals/run_evals.py::_render_results` | `make_zip.py` re-runs evals before packaging | run_evals.py:189, make_zip.py:136 |
| Mutation summary sentence comes from mutate.py | `evals/mutate.py::run_mutations` | run_evals.py:184-186 | mutate.py:108-112 |
| PLAN.md's `(evals/results.md)` link is rewritten to `(RESULTS.md)` at zip time — keep that literal link text | `scripts/make_zip.py` | test_make_zip.py:58-64 | make_zip.py:96 |
| No test pins PLAN.md/results.md wording (only filenames/links) | tests/ | — | grep of tests for "PLAN.md"/"results.md" |

Plan: rewrite PLAN.md in place; edit only the f-string/report text in `_render_results` and
the `summary` string in mutate.py; run `evals/run_evals.py` to regenerate results.md; run
`scripts/make_zip.py` (which gates on tests + evals) to rebuild the zip.

## Invariants and recovery

invariants n/a: doc-text-only change; no state, schema, or behavior touched. Eval pass/fail
logic (`hard_fail`, run_evals.py:192) is untouched.

## Verification

- **Contract test:** the existing suite already pins the mechanics this change could break:
  `test_make_zip.py:58-64` asserts the results link rewrite still works, and
  `make_zip.py` refuses to package unless the full test + eval suites pass.
- tests n/a beyond that: wording-only change to report text; no new assertable behavior.
- **Before/after:** before — PLAN.md §4 is a 24-line field dump and results.md headings are
  engineering shorthand; after — both read plainly, evals still 0 mismatches / 25 of 26
  variants passing, zip rebuilds clean.

## Receipts

| field | value |
|---|---|
| closing commit | 7ccb6cb |
| files changed | PLAN.md, evals/run_evals.py, evals/mutate.py, evals/results.md (regenerated) |
| test | tests n/a: wording-only change; full suite + evals re-run green via make_zip.py (exit 0) |
| before / after | before: §4 data model was a 24-line field dump, results headings were engineering shorthand ("clause-level confusion", "deliberate-break checks"); after: mermaid ER diagram + one-line record table, plain headings ("Clause-by-clause score", "Sabotage checks"). Evals unchanged: 0 mismatches, 25/26 variants, 6/6 with AI check |
| result | zip rebuilt clean: contract-triage-submission.zip 275 KB, sha256 fabe0664… |

Notes / caveats / follow-ups:

- results.md wording lives in `run_evals.py::_render_results` — edit there, not the generated file.
- docs: PLAN.md rewritten this session (it is the doc).
