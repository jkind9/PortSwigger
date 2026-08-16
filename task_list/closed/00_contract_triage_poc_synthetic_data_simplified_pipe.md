---
id: "00"
title: Contract triage - planning, approach and synthetic dataset
status: closed
priority: MED
type: infra
blocked_by: []
blocks: []
verification_test: ""
files:
  - contract-triage/**
  - PLAN.md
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

# Task 00 — Contract triage: planning, approach and synthetic dataset

## In plain English

Plan a small working demo for a job application: a tool that sorts incoming legal
contracts into three piles — fine as-is, seen-this-change-before, and needs-a-lawyer.
This task covers the design document (how the sorting works and why no language model
is allowed to make the safety decisions), plus the fake test contracts the demo will be
judged against, including three booby-trapped ones designed to catch specific weaknesses.
Building the sorting code is separate follow-up work (tasks 01+).

## What

The plan (PLAN.md as single source of truth: framing, retrieval design, mechanism-labelled
ERD, stage-folder structure, evals design, outcomes, appendixed scale path) and the
dataset: house NDA template, six sample contracts (clean / known redlines / novel-nasty /
party-swap probe / structural probe / injection probe), precedent library (10 rows with
machine-checkable bounds), and per-clause ground truth. Scope evolved through review:
deterministic verdict path, escalate-only LLM layer, and an external audit's corrections
(GREEN as precondition conjunction, exception-review metrics, precedent governance).

## Why

The interview brief (PLAN.md:3) asks how AI could help a legal team triage routine
contracts. The eval set is the differentiator — it proves the false-green rate claim
instead of asserting it. Data had to exist before the pipeline can be written or scored.

## How

**Reuse evidence**

| Claim | Existing owner | Callers/consumers | Evidence |
|---|---|---|---|
| Nothing comparable exists — fresh project, only PLAN.md + its HTML render present | n/a | n/a | Glob of project root returned only `PLAN.md`, `Contract Triage Plan.html` |

Plan per PLAN.md §2 with POC simplifications: NDA-only (no order form), plain-text
contracts (no docx/pdf parsing), no database (JSON files), one LLM call per contract,
static HTML queue report as the only UI. `contract-triage/` is its own git repo whose
commit timestamps double as the build log shipped in the zip.

## Invariants and recovery

invariants n/a: single-run demo script over static files; no persistent state, no
processes, nothing deployed.

## Verification

- **Contract test:** `evals/run_evals.py` (next session) scores pipeline output against
  `evals/ground_truth.json`; exact assertions: false-green count == 0, contract 03 overall
  == RED, clause 03/7 (unlimited liability) != AMBER despite P3 being a near-miss precedent.
- **Before/after:** baseline is 100% of clauses human-read; target from ground truth is
  25/31 clauses auto-greened (~81%, matching the brief's "80% boilerplate" claim).

tests n/a (this session): data-only session — the eval harness that consumes this data is
the next session's code work and is itself the test.
docs: contract-triage/README.md written this session — stage-by-stage I/O contracts with
example artifacts; updates alongside each stage as it lands.

## Receipts

| field | value |
|---|---|
| closing commit | a194e63..bbe1b9f (contract-triage repo, 8 commits 10:39–11:03) |
| files changed | PLAN.md; data/templates/nda_house_template.txt; data/sample_contracts/01–06; data/precedents.json; evals/ground_truth.json |
| test | tests n/a: planning + dataset task; the dataset IS the test fixture — golden tests over it landed with task 01 (43 passing) |
| before / after | before: brief + empty folder; after: single-source plan (9 sections + appendix) and a 6-contract eval set with per-clause ground truth incl. 3 adversarial probes |
| result | plan survived one design pivot (LLM removed from verdict path, re-added as escalate-only layer) and an external audit (5 findings accepted, 2 countered) — recorded in git history 10:39→11:03 |

Notes / caveats / follow-ups:

- Follow-ups are their own tasks: 01 (p1 parsing — done), 02 (p2 deviation — next),
  then p3/p4/p5, evals harness, one-pager, video, zip.
- Ground truth for the party-swap probe encodes an EXPECTED deterministic miss —
  that is deliberate (characterised blind spot), not an unfilled receipt.
