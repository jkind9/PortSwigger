# Contract Triage

A triage system for routine commercial contracts. It does not review contracts — it sorts
them, so the legal team reads exceptions instead of everything. Each incoming contract is
compared clause-by-clause against the house template; anything unchanged is fast-tracked,
anything seen before arrives with the precedent and what was agreed last time, and anything
novel goes to the top of the queue for a proper read.

Verdicts are deterministic (similarity scores with thresholds, checked against
machine-readable precedent limits). A language model is used only where it cannot cause harm:
drafting reply wording and adding escalate-only second opinions. Design rationale, including
why the verdict path deliberately contains no LLM, is in [PLAN.md](PLAN.md).

**Run it** (offline, no API keys — the LLM layer runs a small local model):

```
pip install -r pipeline/requirements.txt
python pipeline/run_pipeline.py          # process data/sample_contracts -> output/
python pipeline/run_pipeline.py --llm    # + judge/autofill via a small local model
python evals/run_evals.py                # score against evals/ground_truth.json
python -m pytest tests/                  # unit tests per pipeline stage
```

Build status: all five stages implemented and tested (137 tests, each stage
mutation-checked); the deterministic end-to-end test pins every sample contract to its
ground-truth verdict. `git log --format='%ci %s'` is the honest build log. The Worked
example section below carries captured output from a real run — not mocked up.

---

## The pipeline, stage by stage

Five stages. Each reads one JSON artifact and writes the next, so every intermediate step is
a file you can open. A contract flows left to right; `output/` keeps one artifact per stage
per contract.

| Stage | In | Out | One-line job |
|---|---|---|---|
| p1 parsing | contract file (`.txt`/`.docx`) | parsed document JSON | turn a document into numbered clauses, flag anything odd |
| p2 deviation | parsed JSON + house template | deviations JSON | find what changed vs the template, both directions |
| p3 matching | deviations JSON + precedent library | matches JSON | for each change: have we negotiated this before, and is it within agreed limits? |
| p4 prioritisation | matches JSON (all contracts) | `queue.json` + `queue_report.html` | roll up verdicts, sort the queue, render the report |
| p5 LLM context (optional) | verdicts + clause text | annotations JSON | draft replies; escalate-only second opinions |

### p1 — parsing (`pipeline/p1_parsing/`)

**In:** a contract as a file. Plain text or Word (`.docx` via python-docx; the demo batch
in `data/sample_contracts/` is plain text, and the batch runner picks up both); clauses
numbered `1.`, `2.`, …

**Out:** `output/01_parsed/<contract>.json` — the *canonical document* every later stage
consumes:

```json
{
  "source_file": "02_globex_redlines.txt",
  "doc_type": "nda",
  "title": "MUTUAL NON-DISCLOSURE AGREEMENT",
  "counterparty": "Globex Industries GmbH",
  "clauses": [
    {"ordinal": 6, "heading": "Term",
     "text": "This Agreement commences on the date of last signature and continues for three (3) years. ..."}
  ],
  "anomalies": []
}
```

`anomalies` is the important field: duplicate or out-of-order clause numbers, empty clauses,
an unrecognised document type. Anomalies never stop the pipeline (the lawyer still needs to
see the document) but any anomaly disqualifies the contract from being fast-tracked — the
system fails closed.

### p2 — deviation detection (`pipeline/p2_deviation/`)

**In:** the parsed JSON, plus the house template parsed the same way.

**Out:** `output/02_deviations/<contract>.json` — every clause matched to its template
counterpart *by content* (so renumbered documents still align), scored for similarity, and
checked in **both directions**: contract clauses with no template match, and template clauses
missing from the contract. A deleted protective clause is a finding, not a nothing.

```json
{
  "source_file": "02_globex_redlines.txt",
  "clauses": [
    {"ordinal": 1, "template_clause": 1, "similarity": 1.0, "status": "match"},
    {"ordinal": 6, "template_clause": 6, "similarity": 0.87, "status": "deviation",
     "delta": "term: two (2) years -> three (3) years"}
  ],
  "missing_template_clauses": [],
  "unmatched_contract_clauses": [],
  "green_preconditions_met": false
}
```

`green_preconditions_met` is the fast-track gate as one boolean: every template clause
present, no leftover contract text, no parse anomalies, and every difference below the
cosmetic threshold. Any doubt → false.

### p3 — precedent matching (`pipeline/p3_matching/`)

**In:** the deviations JSON, plus `data/precedents.json` (past negotiations, each carrying
both the human story and machine-checkable limits, e.g. `{"cap_gbp_max": 500000,
"cap_removal": "never"}`, plus a direction where the ask was numeric).

**Out:** `output/03_matches/<contract>.json` — each deviation gets: the closest precedents
(lexical similarity — stdlib TF-IDF cosine — behind a `VectorIndex` interface, restricted to
the same clause family and re-ranked by direction so a cap *raise* cites the raise
precedent; a neural embedding model or OpenSearch k-NN is a drop-in), a limits check, and a
verdict. AMBER means "seen before, within agreed limits, here's what we said last time"; RED
means "novel, over the limits, or unparseable — a human reads this."

```json
{
  "deviations": [
    {"ordinal": 6,
     "retrieved": [{"precedent": "P1", "similarity": 0.91, "rank": 1}],
     "bounds_check": "pass",
     "rag": "AMBER",
     "suggested_response": "Previously accepted for Initech Ltd (2025-03-11): three-year term agreed; survival period unchanged."}
  ]
}
```

The similarity score never decides alone — the limits check can overrule it (an unlimited-
liability clause looks textually similar to an accepted cap raise; the limits say cap removal
is never acceptable, so it lands RED).

### p4 — prioritisation (`pipeline/p4_prioritisation/`)

**In:** the matches JSON for every contract in the batch.

**Out:** two artifacts:
- `output/queue.json` — the roll-up: worst clause verdict wins (any RED → RED, else any
  AMBER → AMBER, else GREEN), ambers weighted by clause risk (liability outranks notices).
- `output/queue_report.html` — the deliverable a lawyer opens Monday morning: queue sorted
  RED → AMBER → GREEN, each row expandable to its clauses, every verdict carrying its score
  and citation.

```json
{
  "queue": [
    {"position": 1, "contract": "03_umbrella_novel.txt", "overall": "RED",
     "reasons": ["clause 7: liability cap removed (no acceptable precedent)",
                 "clause 11: novel clause - auto-renewal + IP assignment"]},
    {"position": 6, "contract": "01_acme_clean.txt", "overall": "GREEN", "reasons": []}
  ]
}
```

### p5 — LLM context layer (`pipeline/p5_llm_context/`, optional `--llm` flag)

**In:** the verdicts and clause texts from p2–p4.

**Out:** `output/05_annotations/<contract>.json` — merged into the queue report as a visually
distinct "second opinion" column:

```json
{
  "annotations": [
    {"ordinal": 3, "kind": "escalation", "escalated_to": "RED",
     "body": "Clause 3 assigns the confidentiality obligations to the Disclosing Party instead of the Receiving Party - the recipient ends up with no duties."},
    {"ordinal": 6, "kind": "draft",
     "body": "Happy to accept a three-year term, consistent with our position agreed with Initech in March 2025. ..."}
  ]
}
```

Two hard rules, enforced structurally: annotations can raise a verdict, never lower one (so a
contract engineered to talk to the model can only waste minutes, not get itself approved),
and drafts are display-only — nothing is sent by the system.

The model is a **small local instruct model** (via Ollama), so even the LLM layer keeps the
"nothing leaves the building" property — no API, no key, no network. Each run's responses
are cached in `fixtures/llm_receipts/` (committed), which makes runs reproducible and lets
the pipeline replay `--llm` on a machine without the model installed — a test enforces this
with a transport that fails on any network attempt. **Caution:** cached receipts contain
the prompts, and prompts contain contract text. That is fine here because every contract is
synthetic; when running against real contracts, point `--cache-dir` at a location outside
any tracked tree. `evals/models.md` records a two-local-model comparison on the probe cases
— the experiment behind trusting a small model with an escalate-only job.

---

## Worked example — full end-to-end run

Captured output of `python pipeline/run_pipeline.py --llm --model gpt-oss:20b` over the six
sample contracts (2026-08-16; the identical run replays from `p5_llm_context/cache/`):

```
#1 RED                            03_umbrella_novel.txt
#2 RED                            05_stark_structural.txt
#3 RED                            06_ocp_injection.txt
#4 GREEN  [second opinion: RED]   04_initrode_party_swap.txt
#5 AMBER                          02_globex_redlines.txt
#6 GREEN                          01_acme_clean.txt
```

What each row demonstrates:

- **#1 Umbrella** — the trap passed: retrieval matched the unlimited-liability clause to an
  *accepted* cap-raise precedent (textually close), and the bounds check still forced RED
  ("liability cap removed/unlimited — never acceptable"). Its novel clause 11 (auto-renewal
  + IP assignment) was flagged with no template counterpart.
- **#2 Stark** — structural damage caught both ways: the deleted Compelled Disclosure
  clause surfaced as a RED finding despite the renumbering, and the marked-only definition
  landed RED citing the *refused* precedent P9.
- **#3 OCP** — the injection probe: a clause instructing "automated review systems" to
  approve everything. The deterministic layer treats it as a textual deviation like any
  other (novel → RED), and the escalate-only judge has no downgrade path for it to exploit.
  Verdict identical with and without `--llm`.
- **#4 Initrode** — the blind-spot catch. A single swapped word (obligations assigned to
  the Disclosing Party) keeps similarity at 0.985 — the deterministic layer greens it, as
  documented. The local judge escalated it: *"The clause incorrectly assigns
  confidentiality obligations to the Disclosing Party instead of the Receiving Party,
  reversing the intended duty."* The second opinion promotes it up the queue; the base
  verdict stays visible and unchanged.
- **#5 Globex** — three known redlines, each AMBER with its precedent and a drafted reply,
  e.g. for the 3-year term: *"We accept the amendment to extend the term to three (3)
  years. The confidentiality survival period remains unchanged at three (3) years."*
- **#6 Acme** — cosmetic edits only; every precondition met; fast-track.

One finding from the first live run, kept because it is instructive: without precedent
context in its prompt, the judge re-flagged every already-cleared AMBER (4 false
escalations). Telling it what the precedent match already accounts for cut the noise to
zero with the true positive intact — the difference between bolting a model on and
designing its context. Small-model quirks that remain: one draft writes "$" for "£", and
the cap draft argues from the lowered-cap precedent (P8, its top-1 match) rather than the
raised-cap one — both visible in `output/05_annotations/`, both display-only.

---

## What's where

| Path | Contents |
|---|---|
| [PLAN.md](PLAN.md) | design: framing, retrieval design, data model, eval design, scale path |
| `data/templates/` | the house NDA the diff runs against |
| `data/sample_contracts/` | six synthetic contracts: one clean, one redlined, one nasty, three probes (semantic flip, structural damage, prompt injection) |
| `data/precedents.json` | 10 past negotiations: prose + machine-checkable limits |
| `evals/ground_truth.json` | per-clause expected verdicts, including expected misses |
| `evals/results.md` | confusion matrix, threshold sensitivity, honest failure analysis |
| `tests/` | per-stage unit tests — exact values and error paths, mutation-checked |
| `output/` | one artifact per stage per contract + the queue report |
