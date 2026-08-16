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

Build status: p1 implemented and tested; p2–p5 contracts defined below, implementation in
progress — `git log --format='%ci %s'` is the honest build log. When the pipeline is
complete, the Worked example section below gets the captured output of a full end-to-end
run over the six synthetic contracts — the README shows real output, not promised output.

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

**In:** a contract as a file. Plain text or Word; clauses numbered `1.`, `2.`, …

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
"cap_removal": "never"}`).

**Out:** `output/03_matches/<contract>.json` — each deviation gets: the closest precedents
(found by embedding similarity, restricted to the same clause family), a limits check, and a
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
"nothing leaves the building" property — no API, no key, no network. Each run's outputs are
cached in `pipeline/p5_llm_context/cache/`, which makes runs reproducible and lets the
pipeline replay `--llm` on a machine without the model installed. `evals/models.md` records
the small-local-vs-frontier comparison on the probe cases — the experiment behind trusting a
small model with an escalate-only job.

---

## Worked example — full end-to-end run

*(Generated section: filled with the captured output of `python pipeline/run_pipeline.py
--llm` over `data/sample_contracts/` once p2–p5 land. It will show: the queue as the lawyer
sees it — six contracts sorted RED → GREEN; one AMBER expanded with its precedent citation
and local-model draft reply; the party-swap escalation the deterministic layer missed and
the judge caught; and the injection probe staying RED end-to-end. Until then, this section
is deliberately empty rather than mocked up.)*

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
