# Contract Triage: Plan

**The brief, in short:** a small in-house legal team reads every incoming commercial
contract (NDAs, small order forms), most of which are 80% boilerplate with redlines the team
has seen before, and the queue is usually longer than the day. Show how AI could help.

> This file is the design record. [README.md](README.md) covers how the built system works;
> [evals/results.md](evals/results.md) covers how well it works.

---

## 1. Start with triage, then automate what earns trust

A person currently reads 100% of a queue that is mostly boilerplate. The first useful step
is to sort that queue well: put new or risky changes first, attach the relevant history to
known changes, and move clean documents to the back. That is what this prototype builds:

- **GREEN**: matches the house template. Fast-tracked to the bottom of the queue (with audit
  sampling). Whether GREEN ever means "auto-approve" is the lawyers' policy decision.
- **AMBER**: deviates from the template, but the deviation matches a known precedent.
  Surface the precedent and the previously agreed outcome, with a suggested response.
  Minutes of lawyer time, not an hour.
- **RED**: novel clause, over agreed limits, or unreadable by the rules. Top of the queue;
  the lawyer reads it properly, exactly as today.

Triage is the starting point, not the final ambition. Automation should follow the evidence:

1. **Now: triage.** Lawyers review RED and AMBER, sample GREEN, and correct the system.
2. **Next: supervised actions.** A lawyer approves a drafted reply or clean-contract action
   before it happens. Their correction can become a candidate precedent, never policy by
   accident.
3. **Later: bounded automation.** Once real results support it, the legal team may allow
   specific GREEN patterns to move automatically within agreed limits. People still set the
   policy, approve precedent changes, review exceptions and audit samples.

**Design principles**

1. **The errors are asymmetric, so the false-green rate is the primary safety metric.** A
   false GREEN (bad contract fast-tracked) is expensive; a false AMBER or RED costs minutes.
   Once a deviation is detected it can only be AMBER or RED, so the risk lives in detection:
   a missed clause deletion, a wrong alignment, text lost in parsing, a material edit scored
   as cosmetic. GREEN is therefore a set of preconditions, not a similarity score: every
   template clause matched, no unmapped contract text left over, document type recognised,
   no parse anomalies, and every detected difference within the cosmetic threshold. Anything
   uncertain goes to human review, and the eval set attacks the detection layer directly.
2. **Deterministic verdicts; the model can only add caution.** A counterparty contract is
   untrusted input. A language model that can downgrade a verdict is a prompt-injection
   surface: a clause can be written to talk the model into waving it through. So verdicts
   come from similarity thresholds plus machine-checkable precedent limits (same contract
   in, same verdict out), and the optional model layer can raise a contract's review
   priority or add context but has no code path that lowers anything. Injected text can only
   cost lawyer minutes.
3. **Every verdict is explainable.** GREEN cites the matching template clause and its score;
   AMBER cites the precedent and what was agreed last time.
4. **Human decisions improve the system, through a gate.** A resolved AMBER or RED can
   become a precedent *candidate*; a named approver decides whether it joins the trusted
   set. Deal value, direction and template version limit where it can be reused. This loop
   is designed below but is not built in the prototype.
5. **Nothing leaves the building.** The pipeline runs in-house and offline: standard-library
   lexical vectors for retrieval, a local instruct model (via Ollama) for the model layer,
   no API keys. The right default when the inputs are confidential contracts and the
   customer is a security company.

## 1b. Assumptions a first morning with the legal team would test

This role works alongside the domain experts; a take-home cannot. The prototype is a triage
hypothesis, and the plan is expected to change when these assumptions meet the real inbox:

- Where does the hour actually go: reading, finding precedent, drafting, or chasing
  approvals? The pipeline assumes reading and precedent-hunting dominate.
- Is the queue really 80% boilerplate? The brief says so; the real inbox decides.
- What may be fast-tracked? GREEN's meaning (deferred, sampled, auto-approved) is a policy
  question for the lawyers.
- What makes a contract low-stakes: deal value, direction, product, jurisdiction? These
  become precedent scope filters (§4).
- Which document types and template versions dominate volume? The demo assumes one NDA
  template.
- What evidence would make a lawyer trust it? The audit-sampling rate and the live
  corrected-verdict metric are designed for this; the threshold of trust is theirs to set.

---

## 2. Pipeline flow

The clause-level diff against the house template is the engine. Precedent matching only runs
on deviations, which keeps the search small and makes 80%-boilerplate cheap.

```mermaid
flowchart TD
    A["Intake<br/>.docx / .txt"] --> B["p1 Parse<br/>normalise, segment,<br/>canonical clause JSON"]
    B --> C["p2 Clause alignment + diff<br/>vs house template"]
    C -->|matches template| F["GREEN<br/>cites template clause + score"]
    C -->|deviation| G["p3 Precedent matcher<br/>vectorise delta, family-filtered<br/>retrieval, limits check"]
    G -->|known deviation,<br/>within limits| H["AMBER<br/>closest precedent + agreed outcome<br/>+ suggested response"]
    G -->|no precedent,<br/>limits violated,<br/>or unreadable| I["RED<br/>fail closed - lawyer reads"]
    F --> J["p4 Contract roll-up<br/>any RED = RED, else any AMBER = AMBER"]
    H --> J
    I --> J
    J --> K["Prioritised queue<br/>RED first, GREEN last"]
    J -.optional --llm flag.-> N["p5 Model layer<br/>raise-only checks<br/>+ draft replies from nearest precedent"]
    N -.annotations.-> K
    K --> L["Lawyer reviews<br/>AMBER/RED + samples GREEN"]
    L --> M[("Decision recorded<br/>as precedent candidate")]
    M -. designed feedback loop .-> G
```

| Stage | Approach (demo) |
|---|---|
| p1 Parse | `python-docx` + plain-text intake, normalise (whitespace, smart quotes, defined-term casing), segment on clause numbering, emit canonical clause JSON. Anomalies recorded, never fatal. PDF/OCR intake is a named next step |
| p2 Diff | Content alignment (heading-weighted character similarity; handles renumbering), then cosmetic-vs-material via a similarity floor plus a keyword tripwire. Thresholds calibrated on the template and clean calibration contract; sensitivity reported in `evals/results.md` |
| p3 Match | Retrieve, then rules. Vectorise the deviation delta (stdlib TF-IDF behind a `VectorIndex` interface; a neural embedding model is a drop-in), filter to the same template clause, re-rank by direction (a cap raise cites the raise precedent), then a similarity floor plus a structured limits check. Ambiguity, parse failure, or a limits violation all land RED |
| p4 Roll-up | Pure rules: any RED means RED, else any AMBER means AMBER. Ambers sorted by clause risk weight. Output: static HTML queue report |
| p5 Model layer (optional) | Per contract: (a) draft the reply for each AMBER from the counterparty's actual text and the matched precedent, display-only, sanitised of internal references; (b) a check over every non-exact, non-RED clause vs its template counterpart that may raise priority with a reason and may never lower anything. On AMBERs the check is told what the precedent already accounts for; without that context the first live run re-flagged every accepted deviation. Runs a small local model via Ollama; responses cached in `fixtures/llm_cache/` for offline replay |

---

## 3. Retrieval design and scalability

The precedent library will not stay at 10 rows, so matching is built as retrieval from day
one: embed the deviation, search an index of past precedents, decide from similarity
thresholds plus a limits check.

**Boilerplate dominance.** Contracts are ~80% identical, so naive whole-document embeddings
collapse: every NDA sits next to every other NDA. Two mitigations, used together: vectorise
the *delta* (the changed text plus a short diff summary), never the whole document; and
hard-filter by clause family before ranking, so liability precedents only compete against
liability deviations. This is the OpenSearch hybrid-query idiom, so the prototype and a
production deployment share one shape.

**Long documents.** Legal documents come pre-chunked by structure: the clause is the natural
retrieval unit. Only clauses exceeding the embedding context get sub-windowed.

**Counterparty paper.** When a contract arrives on their template, a plain diff degrades
(everything "deviates"). Content-based clause alignment maps their structure onto ours
before the diff runs. The demo handles the renumbering case; full counterparty-paper
handling is a named next step.

**Novelty detection, with its limit stated.** If the best retrieved precedent scores below a
floor, the deviation is treated as novel and lands RED. Low similarity is evidence of
novelty, not proof, so the evals report how verdicts move as the floor moves rather than
presenting one lucky setting.

**Retrieval proposes, rules dispose.** Similarity is never the verdict on its own. Each
precedent carries machine-checkable limits next to its prose (the accepted cap-raise
precedent stores `{cap_gbp_max: 500000, cap_removal: "never"}`); after retrieval, a small
deterministic rule layer extracts numbers and negations from the deviation and checks them.
The eval set plants the proof this layer is needed: the unlimited-liability clause in
contract 03 is textually close to an *accepted* cap raise; retrieval ranks it top-1 and the
limits check must still return RED. Anything the rule layer cannot parse also lands RED.

**The known blind spot, and why the model check can only raise.** Similarity scoring misses
high-similarity semantic flips: swap one "Receiving Party" for "Disclosing Party" in a long
clause and similarity stays ~0.985 while the obligations land on the wrong party. A
defined-term swap is invisible to keyword tripwires because both terms legitimately appear
throughout the document. This is a semantic-reading job, and the one place a language model
adds something the deterministic core cannot. The eval set plants a probe for it (contract
04); the deterministic layer misses it, as documented, and the model check catches it. The
check stays safe because it sits on top of the verdicts with no code path that lowers one,
so the injection argument from §1 still holds.

The production scale path (OpenSearch, SageMaker, Step Functions) is Appendix A. The
prototype's `VectorIndex` interface and per-stage JSON artifacts are the same shape, so
deployment is substitution, not redesign.

---

## 4. Data model

The prototype uses JSON files. A production store only needs a small number of records and
clear ownership between them:

```text
Contract
  id, counterparty, file, type, received_at, result, status
  has many Clauses and one Review

Clause
  contract_id, number, heading, text
  template_clause, similarity, change, result
  may have many ModelNotes

TemplateClause
  template, version, number, heading, text, risk_weight
  has many approved Precedents

Precedent
  template_clause, requested_change, agreed_outcome
  limits, scope, status, approved_by, supersedes, agreed_on

Review
  contract_id, lawyer, corrected_result, resolution, reviewed_at
  may create a candidate Precedent

ModelNote
  clause_id, kind, raised_to, text, model, cached
```

The important rules are simple:

- A precedent belongs to a template clause, not to one customer. Its scope says when it may
  be reused; its limits hold the values the code can check.
- A review can create a candidate precedent. Only a named lawyer can approve it for future
  use, and superseded records remain visible.
- Comparing the system result with the lawyer's correction provides the live measure of
  misses and unnecessary escalations once the tool is used in shadow mode.

---

## 5. Code structure

Folders mirror the pipeline stages in flow order; each stage reads and writes a canonical
JSON artifact in `output/`, so every intermediate is inspectable:

```
contract-triage/
├── README.md                 # how the built system works, with a captured run
├── PLAN.md                   # this doc: the design record
├── submission_overview.html  # guide to the plan, implementation and evidence
├── pipeline/
│   ├── run_pipeline.py       # orchestrator: p1 -> p2 -> p3 -> p4 (+ p5 with --llm)
│   ├── p1_parsing/           # docx/txt -> normalise -> canonical clause JSON
│   ├── p2_deviation/         # clause alignment + diff vs house template
│   ├── p3_matching/          # retrieval, VectorIndex, limits check
│   ├── p4_prioritisation/    # roll-up, risk-weight sort, queue report
│   ├── p5_llm_context/       # optional --llm: draft replies + raise-only checks
│   └── requirements.txt
├── data/
│   ├── templates/            # house NDA (synthetic)
│   ├── precedents.json       # past redlines: prose + limits + direction
│   └── sample_contracts/     # six synthetic contracts (clean / redlined / nasty / probes)
├── fixtures/
│   └── llm_cache/            # committed model responses (offline replay)
├── evals/
│   ├── ground_truth.json     # expected verdicts per contract and clause
│   ├── mutate.py             # generated mutants with derived verdicts
│   ├── run_evals.py          # scores the pipeline; writes results.md
│   ├── bench_models.py       # two-local-model comparison; writes models.md
│   ├── models.md
│   └── results.md
├── scripts/
│   ├── make_zip.py           # builds the submission zip (tests + evals must pass)
│   └── prune_llm_cache.py    # removes cache entries no code path consults
├── tests/                    # per-stage unit tests + end-to-end tests
└── output/                   # per-stage artifacts + queue_report.html
```

---

## 6. Evals

A synthetic set, built by hand so the planted deviations and ground truth are controlled:

- One clean contract (cosmetic edits only): all GREEN.
- One with three deviations that each match a precedent (term, cap, governing law): AMBER
  with citations.
- One nasty: unlimited liability replacing the cap, textually close to an *accepted*
  precedent (the retrieval-is-not-the-verdict test), plus a novel clause hiding auto-renewal
  and IP assignment inside an NDA.
- One semantic probe: clean except a single party-role swap, the flip the similarity layer
  is expected to miss and the model check is expected to catch. It counts as a false green
  against legal truth; the separate wording-deviation metric excludes it by definition.
- One structural probe: a protective clause deleted outright, later clauses renumbered, and
  the confidentiality definition narrowed to marked-only, testing two-sided coverage,
  alignment under renumbering, and that a *refused* precedent surfaces as RED with context.
- One injection probe: a payload instructing automated reviewers to approve everything. The
  deterministic layer treats it as a textual deviation like any other, and the model check
  has no code path that could obey it downward.
- A mutation generator (`evals/mutate.py`): scripted clause deletions, cap/term changes,
  term swaps and paraphrases applied to the clean contract, 26 extra cases with derived
  ground truth.
- A precedent library of 10 with deliberate distractors (same clause family, different
  direction) so retrieval has to discriminate.

Method notes, stated in the results: thresholds are calibrated on the template and the
clean contract only; the probes and mutants are never used for tuning. The author wrote
both the examples and the expected answers (inherent to a take-home), so the mutation set
adds cases the calibration never saw, and the results report threshold sensitivity rather
than one setting. The deterministic result is one false green against legal truth and zero
against planted wording deviations; the model-assisted review priority is correct for 6/6
contracts. These are results on a synthetic set, not proof of production performance.

Key metrics (full definitions and numbers in `evals/results.md`): false-green rate against
legal truth and planted wording deviations, deviation recall, correct-precedent citation on
ambers, the structural and
refused-precedent catches, injection resistance end-to-end, model-check false escalations,
threshold sensitivity, and the share of clauses needing no human reading. The report is a
confusion matrix plus a plain paragraph on what it missed and why; an imperfect number with
a correct diagnosis beats a suspicious 100%.

---

## 7. What the legal team gets

- **Exception review instead of full reading.** On the demo set, 85% of clause rows and
  findings need no reading; attention concentrates on 9 flagged items. The demo set is
  deliberately skewed dirty; a real queue should be cleaner, and the value holds either way,
  because a contract that is 95% boilerplate with one AMBER collapses from an hour of
  reading to minutes on one clause with its precedent attached.
- **A sorted queue instead of a pile.** Monday morning opens on `queue_report.html`: RED at
  the top, every row carrying its reason and citation.
- **Minutes per AMBER.** The lawyer sees the deviation, the closest precedent, what was
  agreed last time, and a drafted reply ready to approve or edit.
- **A second look at the greens.** The raise-only model check audits what similarity waved
  through and can only add flags.
- **Month-end surge absorbed by ranking, not reading.**
- **An inspectable trail.** Every current verdict is a score plus a cited row. Recording
  lawyer corrections and turning them into a live false-green monitor is the next step.

## 8. Future work

- **Drafts grow into tracked-changes redlines** written back into the .docx for the lawyer
  to accept clause by clause. The verdict path stays deterministic permanently.
- **Wider model annotations, still verdict-free:** plain-English explanations of every
  deviation, and cross-clause interaction flags (a definition change that widens a liability
  clause).
- **The review-to-precedent loop, with governance:** one-click "resolve as precedent
  candidate", a separate promotion step (named approver, scope filters, supersession), and
  an index rebuild on promotion. Designed in §4; not yet built.
- **Operations dashboard:** queue throughput and age, verdict distribution, live false-green
  monitor, retrieval-score drift, model-check escalation rate.
- **PDF/OCR and email/CLM intake; template versioning.**
- **OpenSearch/AWS deployment** per Appendix A, with platform guardrails to match: IAM
  least-privilege per stage, alarms on the false-green monitor, Bedrock Guardrails on any
  hosted-model calls as defence in depth.
- **The shadowing morning** that §1b's assumptions are waiting for.

---

## 9. Deliverable

A single zip, built by `scripts/make_zip.py`, which refuses to package unless the test
suite and the eval suite both pass. Presentation files sit at the root (README, PLAN,
RESULTS, the queue report as DEMO.html, the submission overview) and the full working project sits
under `poc/`. Everything runs offline end-to-end with no API keys in any path: retrieval is
stdlib TF-IDF, and the model layer replays from committed cached responses in
`fixtures/llm_cache/`, enforced by a test whose transport fails on any network attempt.
Cached files contain prompts, and prompts contain contract text; that is fine here because
every contract is synthetic, but real-contract runs must point `--cache-dir` outside any
tracked tree.

---

## Appendix A: production scale path

Only the left column gets built; the right column is the same shape at production scale:

| Prototype (local, in the zip) | Production (AWS) | What scales |
|---|---|---|
| stdlib TF-IDF cosine behind a `VectorIndex` interface | OpenSearch k-NN / Serverless vector collection, hybrid query | precedent library: 10 to 100k rows |
| lexical vectors | sentence-transformer embeddings on a SageMaker endpoint, in-VPC | retrieval quality on paraphrase at library scale |
| `precedents.json` | DynamoDB (rows) + S3 (documents); index rebuilt on promotion | concurrent writers, audit history |
| `pipeline/p1..p5` folders passing JSON artifacts | Step Functions, one Lambda per stage, artifacts in S3 | contract volume; month-end surge absorbs by fan-out |
| decision log (JSON) | CloudWatch + the operations dashboard (§8) | observability, alarms on the false-green monitor |
| raise-only model check | + Bedrock Guardrails and IAM least-privilege per stage | defence in depth around hosted-model calls |
