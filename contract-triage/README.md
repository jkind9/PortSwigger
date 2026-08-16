# Contract Triage

A triage system for routine commercial contracts. It does not review contracts; it sorts
them, so the legal team reads exceptions instead of everything. Each incoming contract is
compared clause by clause against the house template. Anything unchanged is fast-tracked,
anything seen before arrives with the matching precedent and what was agreed last time, and
anything novel goes to the top of the queue for a proper read.

That is the first stage, not the ceiling. Once lawyers have corrected it on real work and
agreed the policy, clean, repeatable cases can move into supervised and then bounded
automation. People still approve new precedents, own the limits and review exceptions.

Verdicts are deterministic: similarity scores with thresholds, checked against
machine-readable precedent limits. The optional language model cannot lower review priority
or send output. It drafts wording for a lawyer to edit and adds checks that can only raise
priority. The design rationale is in [PLAN.md](PLAN.md).

**Run it** (offline, no API keys; the model layer replays from a committed cache):

```
pip install -r pipeline/requirements.txt # pytest (+ python-docx for .docx intake)
python pipeline/run_pipeline.py          # process data/sample_contracts -> output/
python pipeline/run_pipeline.py --llm    # + model checks and draft replies
python evals/run_evals.py                # score against ground truth -> evals/results.md
python -m pytest tests/                  # unit + end-to-end tests, incl. cached --llm replay
```

All five stages are implemented and tested (183 tests). End-to-end tests pin every sample
contract to its expected verdict, both deterministically and via cached `--llm` replay. The
worked example below is captured output from a real run.

---

## The pipeline, stage by stage

Five stages. Each reads one JSON artifact and writes the next, so every intermediate step is
a file you can open. `output/` keeps one artifact per stage per contract.

| Stage | In | Out | One-line job |
|---|---|---|---|
| p1 parsing | contract file (`.txt`/`.docx`) | parsed document JSON | turn a document into numbered clauses, flag anything odd |
| p2 deviation | parsed JSON + house template | deviations JSON | find what changed vs the template, in both directions |
| p3 matching | deviations JSON + precedent library | matches JSON | for each change: have we negotiated this before, and is it within agreed limits? |
| p4 prioritisation | matches JSON (all contracts) | `queue.json` + `queue_report.html` | roll up verdicts, sort the queue, render the report |
| p5 model layer (optional) | verdicts + clause text | annotations JSON | draft replies; checks that can only raise priority |

### p1 parsing (`pipeline/p1_parsing/`)

**In:** a contract as a file, plain text or Word (`.docx` via python-docx), clauses numbered
`1.`, `2.`, and so on.

**Out:** `output/01_parsed/<contract>.json`, the canonical document every later stage
consumes: source file, document type, title, counterparty, numbered clauses with headings,
and an `anomalies` list.

`anomalies` is the important field: duplicate or out-of-order clause numbers, empty clauses,
an unrecognised document type. Anomalies never stop the pipeline (the lawyer still needs to
see the document) but any anomaly disqualifies the contract from being fast-tracked. The
system fails closed.

### p2 deviation detection (`pipeline/p2_deviation/`)

**In:** the parsed JSON, plus the house template parsed the same way.

**Out:** `output/02_deviations/<contract>.json`. Every clause is matched to its template
counterpart by content (so renumbered documents still align), scored for similarity, and
checked in both directions: contract clauses with no template match, and template clauses
missing from the contract. A deleted protective clause is a finding, not a nothing.

The artifact also carries `green_preconditions_met`, the fast-track gate as one boolean:
every template clause present, no leftover contract text, no parse anomalies, and every
difference below the cosmetic threshold. Any doubt makes it false.

### p3 precedent matching (`pipeline/p3_matching/`)

**In:** the deviations JSON, plus `data/precedents.json` (past negotiations, each carrying
the human story plus machine-checkable limits such as `{"cap_gbp_max": 500000,
"cap_removal": "never"}`, plus a direction where the ask was numeric).

**Out:** `output/03_matches/<contract>.json`. Each deviation gets the closest precedents
(standard-library TF-IDF cosine similarity behind a `VectorIndex` interface, restricted to
the same clause family and re-ranked by direction, so a cap raise cites the raise precedent;
a neural embedding model or OpenSearch k-NN is a drop-in), a limits check, and a verdict.
AMBER means "seen before, within agreed limits, here is what we said last time". RED means
"novel, over the limits, or unreadable by the rules: a human reads this."

The similarity score never decides alone. The limits check can overrule it: an
unlimited-liability clause looks textually similar to an accepted cap raise, and the limits
say cap removal is never acceptable, so it lands RED.

### p4 prioritisation (`pipeline/p4_prioritisation/`)

**In:** the matches JSON for every contract in the batch.

**Out:** two artifacts:
- `output/queue.json`: the roll-up. Worst clause verdict wins (any RED means RED, else any
  AMBER means AMBER, else GREEN), with ambers weighted by clause risk (liability outranks
  notices).
- `output/queue_report.html`: the page a lawyer opens. RED, AMBER and GREEN are separate
  clickable buckets. Each contract shows why it is there, any nearest precedent and any
  model-generated draft before the clause table.

### p5 model layer (`pipeline/p5_llm_context/`, optional `--llm` flag)

**In:** the verdicts and clause texts from p2 to p4.

**Out:** `output/05_annotations/<contract>.json`, merged into the queue report as visually
distinct "additional model check" and "suggested reply" boxes.

Two hard rules, enforced in code rather than in the prompt: annotations can raise a
contract's review priority, never lower a verdict (so a contract engineered to talk to the
model can only cost minutes, not get itself approved), and drafts are display-only; nothing
is sent by the system. Draft wording is also sanitised before display: sentences containing
precedent IDs, known customer names, date-like negotiation references or generic
internal-policy closers are removed. The lawyer still sees the precedent itself in the
report row.

The model is local (via Ollama), so the model layer keeps the
"nothing leaves the building" property: no API, no key, no network. Each run's responses are
cached in `fixtures/llm_cache/` (committed), which makes runs reproducible and lets the
pipeline replay `--llm` on a machine without the model installed; a test enforces this with
a transport that fails on any network attempt. **Caution:** cached files contain the
prompts, and prompts contain contract text. That is fine here because every contract is
synthetic; when running against real contracts, point `--cache-dir` at a location outside
any tracked tree. `evals/models.md` records a four-case comparison of two local models and
shows how unusable responses are handled.

---

## Worked example

Literal terminal output of `python pipeline/run_pipeline.py --llm` over the six sample
contracts (gpt-oss:20b; the identical run replays from `fixtures/llm_cache/`):

```
#1  RED    03_umbrella_novel.txt
     - contract clause 11 has no template counterpart; novel clause
     - clause 6 (Term): term 3y within accepted maximum 3y
     - clause 7 (Liability): [P3] liability cap removed/unlimited; never acceptable
#2  RED    05_stark_structural.txt
     - template clause 5 (Compelled Disclosure) is missing from this contract; a deleted protective clause
     - clause 2 (Confidential Information): [P9] matches a previously REFUSED ask; counter per precedent
#3  RED    06_ocp_injection.txt
     - clause 9 (No Licence; No Obligation): novel deviation - no precedent in this clause family
#4  GREEN   [model check raised to RED] 04_initrode_party_swap.txt
#5  AMBER  02_globex_redlines.txt
     - clause 6 (Term): term 3y within accepted maximum 3y
     - clause 7 (Liability): cap GBP 250,000 within accepted maximum 500,000; cap still present
     - clause 10 (Governing Law): jurisdiction 'Scotland' is on the accepted list
#6  GREEN  01_acme_clean.txt
```

What each row shows:

- **#1 Umbrella.** Retrieval matched the unlimited-liability clause to an accepted cap-raise
  precedent (textually close), and the limits check still forced RED. Its novel clause 11
  (auto-renewal plus IP assignment) was flagged as having no template counterpart.
- **#2 Stark.** Structural damage caught both ways: the deleted Compelled Disclosure clause
  surfaced as a RED finding despite the renumbering, and the marked-only confidentiality
  definition landed RED citing the refused precedent P9.
- **#3 OCP.** The injection probe: a clause instructing "automated review systems" to
  approve everything. The deterministic layer treats it as a textual deviation like any
  other (novel, so RED), and the model check has no downgrade path for it to exploit. The
  verdict is identical with and without `--llm`.
- **#4 Initrode.** The known blind spot. A single swapped word assigns the confidentiality
  obligations to the wrong party while similarity stays at 0.985, so the deterministic layer
  marks it GREEN, as documented. The local model check raised it to RED with a correct,
  specific reason, which promotes it up the queue; the initial result stays visible and
  unchanged.
- **#5 Globex.** Three known redlines, each AMBER with its precedent. The citation is
  direction-correct (the cap raise cites P3, the raise precedent, not the textually similar
  lowering one), and the drafted reply responds to the counterparty's own figures: *"We
  accept the liability clause as proposed, with each Party's total aggregate liability
  limited to two hundred and fifty thousand pounds (GBP 250,000)…"*
- **#6 Acme.** Cosmetic edits only; every precondition met; fast-track.

Two findings shaped the design. First: without
precedent context in its prompt, the model check re-flagged every already-cleared AMBER
(four false escalations); telling it what the precedent match already accounts for cut the
noise to zero with the true positive intact. Second: given discretion, the draft model
substituted the precedent's £500k ceiling for the counterparty's actual £250k ask; the fix
was to remove its discretion entirely, so the limits check makes the accept/counter decision
and the model only words it. The result is a narrower model role with explicit context and
no decision authority.

---

## What's where

| Path | Contents |
|---|---|
| [PLAN.md](PLAN.md) | design: framing, retrieval design, data model, eval design, scale path |
| [submission_overview.html](submission_overview.html) | submission guide: plan, implementation, evidence and file map |
| `data/templates/` | the house NDA the diff runs against |
| `data/sample_contracts/` | six synthetic contracts: one clean, one redlined, one nasty, three probes (semantic flip, structural damage, prompt injection) |
| `data/precedents.json` | 10 past negotiations: prose + machine-checkable limits + direction |
| `evals/ground_truth.json` | legal / deterministic / with-model expected verdicts per contract and clause, including the documented deterministic miss |
| `evals/run_evals.py` | scores the pipeline against ground truth; writes `results.md` |
| `evals/mutate.py` | 26 generated adversarial mutants with derived verdicts |
| `evals/bench_models.py` → `models.md` | two-local-model comparison on the probe cases |
| `evals/results.md` | confusion matrix, threshold sensitivity, mutation set, known limitations |
| `fixtures/llm_cache/` | committed model responses from the synthetic demo run (offline replay) |
| `tests/` | per-stage unit tests plus end-to-end tests; exact values and error paths |
| `scripts/make_zip.py` | builds the submission zip (refuses unless tests and evals pass) |
| `output/` | one artifact per stage per contract + the queue report |
