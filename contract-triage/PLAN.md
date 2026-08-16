# Contract Triage — Plan

**Task:** To help us get to know you better - your thinking, creativity, how you bring ideas to life, and your likely fit for the AI Pioneer role - we'd like you to complete a short task as part of your application. Like a lot of companies, our small in-house legal team gets a steady stream of low-stakes, fairly standard commercial contracts to review - mutual NDAs, small customer order forms, that kind of thing. Most are 80% boilerplate. Where we do get redlines and requests for amends, they're usually questions and edits we've seen before. Right now, every single contract still gets read by a person, and the queue is usually longer than the day. When we reach the end of month or end of quarter, and have lots of sales activity, it can get overwhelming. Your task: Please show us how AI could help with this. How you choose to approach this is completely up to you. Please submit your response as a single zipped file.

> This file is the single source of truth for the design. The repo's commit history doubles
> as the build log — `git log --format='%ci %s'` shows what was built when.

---

## 1. Framing: triage, not automation

The problem is not "review contracts with AI." The problem is **a human currently reads 100% of a queue that is 80% boilerplate**. So the system's job is to sort, not to sign:

- **GREEN** — matches the house template. Fast-tracked to the bottom of the queue (with audit sampling). Whether GREEN ever means "auto-approve" is the lawyers' policy decision, not the system's.
- **AMBER** — deviates from template, but the deviation matches a known precedent. Surface the precedent and the previously agreed outcome as a suggested response. Minutes of lawyer time, not an hour.
- **RED** — novel clause, no precedent. Top of the queue; the lawyer reads it properly, exactly as today.

**Design principles**

1. **Asymmetric errors — false-green rate is the primary safety metric.** A false GREEN (bad contract fast-tracked) is expensive; a false AMBER/RED just costs minutes. Once a deviation is *detected* it can only be AMBER or RED, so a wrong precedent match mis-ranks the queue — but that property says nothing about detection itself, which is where false greens are actually born (a missed clause deletion, a wrong alignment, text lost in parsing, a material edit scored as cosmetic). So GREEN is a *conjunction of preconditions*, not a similarity score: every template clause matched, no unmapped contract text left over, document type recognised, no parse anomalies, and every detected difference allowlisted as cosmetic. Anything uncertain fails closed to human review, and the eval set attacks the detection layer directly (deleted clause, renumbering, narrowed definition, semantic flip).
2. **Deterministic verdicts; LLM as a one-way ratchet.** A counterparty contract is *untrusted input*: an LLM that can downgrade a verdict is a prompt-injection surface — a clause can be written to talk a model into waving it through. So base verdicts come from similarity measures with threshold bounds plus machine-checkable precedent limits (same contract in, same verdict out), and the optional LLM layer is **escalate-only**: it can raise severity or add context, never lower anything. Injected text can only cost lawyer minutes, never wave a contract through.
3. **Every verdict is explainable.** GREEN cites the matching template clause and its similarity score; AMBER cites the precedent ("Clause 7 liability cap — closest precedent: Acme 2025, accepted at £500k").
4. **The lawyer's decision feeds back — through a gate.** Every human resolution of an AMBER/RED becomes a *precedent candidate*; a named approver promotes it into the trusted set. The system gets better at exactly the rate the team uses it — but a one-off concession made under deal pressure must not silently become policy, so candidates carry scope (deal band, direction, template version) and promotion is explicit.
5. **Nothing leaves the building.** The entire pipeline runs in-house and offline — stdlib lexical vectors for retrieval, a local instruct model (via Ollama) for the p5 layer, no API keys, and the LLM run's receipts committed so even replay needs no model installed. A design choice rather than a stated requirement of the brief — but the right default when the inputs are confidential commercial contracts and the customer is a security company.

---

## 1b. Assumptions this prototype tests

The role this is for works *alongside* the domain experts; a take-home cannot. So this
prototype is a **triage hypothesis**, built on assumptions that a first morning shadowing the
legal team would confirm or kill — and the plan is expected to change when they do:

- **Where does the hour actually go?** Reading, finding precedent, drafting the reply, or
  chasing approvals? The pipeline assumes reading + precedent-hunting dominate; if drafting
  or admin dominates, the p5 layer matters more than the triage core.
- **Is the queue really 80% boilerplate?** The brief says so; the eval's time metrics assume
  it. The real inbox decides.
- **What may be fast-tracked?** GREEN's meaning — deferred, sampled, or auto-approved — is a
  policy question for the lawyers, not a system default.
- **What makes a contract "low stakes"?** Deal value, direction (our paper vs theirs),
  product, jurisdiction? These become precedent scope filters (§4).
- **Which document types and template versions dominate volume?** The demo assumes one NDA
  template; template versioning may be the first real-world requirement.
- **What evidence would make a lawyer trust it?** The audit-sampling rate on GREENs and the
  live corrected-RAG metric are designed for this, but the threshold of trust is theirs to set.

---

## 2. Pipeline flow

The clause-level **diff against the house template is the engine**. Precedent matching only runs on deviations, which keeps the search space small and makes 80%-boilerplate cheap.

```mermaid
flowchart TD
    A["Intake<br/>.docx / .txt"] --> B["p1 Parse and ETL<br/>normalise, segment,<br/>canonical clause JSON"]
    B --> C["p2 Clause alignment + diff<br/>vs house template"]
    C -->|matches template| F["GREEN<br/>cites template clause + score"]
    C -->|deviation| G["p3 Precedent matcher<br/>vectorise delta, family-filtered<br/>retrieval, bounds check"]
    G -->|known deviation,<br/>within bounds| H["AMBER<br/>closest precedent + agreed outcome<br/>+ templated suggested response"]
    G -->|no precedent,<br/>or bounds violated,<br/>or unparseable| I["RED<br/>fail closed - lawyer reads"]
    F --> J["p4 Contract roll-up<br/>any RED = RED, else any AMBER = AMBER"]
    H --> J
    I --> J
    J --> K["Prioritised queue<br/>RED first, GREEN last"]
    J -.optional --llm flag.-> N["p5 LLM context layer<br/>escalate-only judge on GREENs/AMBERs<br/>+ suggested-fill drafts from nearest precedent"]
    N -.annotations + escalations.-> K
    K --> L["Lawyer reviews<br/>AMBER/RED + samples GREEN"]
    L --> M[("Decision recorded<br/>as new precedent")]
    M -. feedback flywheel .-> G
```

**Stage notes**

| Stage | Approach (demo) | Notes |
|---|---|---|
| p1 Parse (ETL) | `python-docx` + plain-text intake → normalise (whitespace, smart quotes, defined-term casing) → segment on clause numbering → **canonical clause JSON** | The canonical JSON is the contract between stages; every later stage consumes it. Type ID is a filename/keyword heuristic. PDF/OCR intake is a named next step |
| p2 Diff | Content alignment (heading-weighted character similarity — handles renumbering) → normalised exact match → cosmetic-vs-material via similarity floor + token tripwire; deviation carries its extracted delta | Thresholds calibrated on the eval set; sensitivity reported in `evals/results.md` |
| p3 Precedent match | **Retrieve, then rules.** Vectorise the deviation delta (stdlib TF-IDF behind a `VectorIndex` interface — a neural embedding model is a drop-in) → top-k hard-filtered by template clause, direction-aware re-rank (a cap RAISE cites the raise precedent, not the lowering distractor) → similarity floor + structured bounds check → AMBER or RED | Fully deterministic. Ambiguity, parse failure, or bounds violation breaks upward to RED (fail closed) |
| p4 Roll-up + queue | Pure rules: any RED → RED; else any AMBER → AMBER; else GREEN. Ambers sorted by clause `risk_weight` (liability > notice period). Output: static HTML queue report | Answers the actual stated pain: "the queue is longer than the day" |
| p5 LLM context (optional, `--llm`) | Flag-gated calls per contract: (a) **suggested fill** — draft the reply for each AMBER from the counterparty's actual clause text and the matched precedent's agreed position, display-only; (b) **escalate-only judge** — semantic audit of every non-exact, non-RED clause vs its template counterpart; may raise severity with a reason, may never lower it. On AMBERs the judge is told what the precedent match already accounts for — without that context the first live run re-flagged every accepted deviation | Runs a **small local instruct model** (via Ollama) so even the LLM layer stays in-house — no API, no key. Run receipts cached in `fixtures/llm_receipts/` for reproducible replay on machines without the model. `evals/models.md` compares two local models on the probe cases — "no LLM in the verdict path" is a conclusion from the injection experiment (§6), not an article of faith |

---

## 3. Retrieval design and scalability

The precedent library will not stay at 10 rows, so precedent matching is built as retrieval
from day one: embed the deviation, search a vector index of past precedents, decide from
similarity thresholds plus a bounds check.

**The boilerplate-dominance problem.** Contracts are ~80% identical boilerplate, so naive
embeddings collapse: every NDA sits next to every other NDA and similarity search
discriminates on nothing. Two mitigations, used together:

1. **Vectorise the delta, not the document.** The unit indexed and queried is the *deviation* —
   the changed text plus a short diff summary — never the whole contract or whole clause.
   What matters for precedent matching is what changed, not what is.
2. **Hybrid search: metadata filter before k-NN.** Every precedent carries its
   `template_clause_id`; retrieval hard-filters to the same clause family before vector
   ranking, so liability precedents only compete against liability deviations. This is the
   OpenSearch hybrid-query idiom, so POC and production share one shape.

**Long documents / windowing.** Legal documents come pre-chunked by structure: the clause is
the natural retrieval unit, and fixed-token windowing is the wrong default. Only clauses that
exceed the embedding context get sub-windowed (sentence-boundary splits with overlap;
similarities max-pooled back to clause level).

**Counterparty paper.** When a contract arrives on *their* template, textual diff-vs-template
degrades (everything "deviates"). Content-based clause alignment — nearest template clause by
heading-weighted similarity (semantic embeddings are the upgrade for harder paraphrase) —
maps their clause structure onto ours before the diff runs. The demo
handles the renumbering case; full counterparty-paper handling is a named next step.

**Novelty detection, with its limits stated.** If the best retrieved precedent scores below a
similarity floor, the deviation is treated as novel → RED. Low embedding similarity is
*evidence* of novelty, not proof — the floor is a calibrated threshold, so the evals report
its sensitivity (how verdicts move as the floor moves) rather than presenting one lucky
setting as the system.

**Retrieval proposes, rules dispose.** Similarity is never the verdict on its own. Each
precedent carries machine-checkable bounds alongside its prose (e.g. the accepted cap-raise
precedent stores `{cap_gbp_max: 500000, cap_removal: "never"}`); after retrieval, a small
deterministic rule layer extracts numbers and negations from the deviation and checks them
against the matched precedent's bounds. The eval set plants the proof this layer is needed:
the unlimited-liability clause in contract 03 is textually close to precedent P3 (an
*accepted* cap raise to £500k) — retrieval ranks P3 top-1, and the bounds check must still
return RED. A similarity score alone amber-waves exactly the clause that matters most.
Anything the rule layer cannot parse breaks upward to RED.

**The deterministic blind spot, and why the judge is escalate-only.** Similarity scoring has
one failure mode worth naming: high-similarity semantic flips. Swap a single "Receiving
Party" to "Disclosing Party" in a long clause and similarity stays ~0.985 while the
obligations land on the wrong party — and a defined-term swap is invisible to token
tripwires because both terms legitimately appear throughout the document. (Cruder flips are
caught: a two-word swap in a short clause drops below the cosmetic floor, and moved
negations hit the tripwire — the probe is deliberately the subtle survivor.) This is a semantic-reading job, and it is
the one place an LLM judge adds something the deterministic core cannot. The eval set plants
a probe for it: contract 04 is clean except for one party-role swap. The deterministic layer
misses it (reported honestly as the characterised blind spot); the judge escalates it. The
judge stays safe because it is a one-way ratchet layered *on top of* the similarity verdicts:
it annotates and escalates for context, and has no code path that lowers a verdict — so the
prompt-injection argument from §1 still holds.

The production scale path (OpenSearch, SageMaker, Step Functions) is deliberately an
appendix — see Appendix A. The POC's `VectorIndex` interface and per-stage JSON artifacts are
the same shape, so deployment is a substitution exercise, not a redesign.

---

## 4. Data model (ERD)

```mermaid
erDiagram
    CONTRACT_TYPE ||--o{ CONTRACT : "filename plus keyword heuristic"
    CONTRACT_TYPE ||--o{ TEMPLATE : "static config lookup"
    TEMPLATE ||--|{ TEMPLATE_CLAUSE : "python-docx plus regex clause segmentation"
    CONTRACT ||--|{ CLAUSE : "python-docx or txt plus regex segmentation and normalisation"
    TEMPLATE_CLAUSE ||--o{ CLAUSE : "alignment by heading-weighted content similarity"
    CLAUSE ||--o| DEVIATION : "normalised exact match then rapidfuzz below threshold"
    TEMPLATE_CLAUSE ||--o{ PRECEDENT : "FK recorded at review time"
    DEVIATION ||--o{ DEVIATION_MATCH : "delta embedding plus kNN cosine retrieval"
    PRECEDENT ||--o{ DEVIATION_MATCH : "clause-family metadata filter then vector index"
    CLAUSE ||--o{ LLM_ANNOTATION : "flag-gated LLM call, escalate-only"
    CONTRACT ||--o| REVIEW : "human lawyer decision"
    REVIEW ||--o{ PRECEDENT : "creates candidate - explicit promotion then index rebuild"

    CONTRACT_TYPE {
        int id PK
        string name "NDA or order-form"
    }
    TEMPLATE {
        int id PK
        int type_id FK
        string version
    }
    TEMPLATE_CLAUSE {
        int id PK
        int template_id FK
        string heading
        text canonical_text
        int risk_weight "liability highest"
    }
    CONTRACT {
        int id PK
        int type_id FK
        string counterparty
        datetime received_at
        string overall_rag "GREEN AMBER RED"
        string status "queued reviewed signed"
    }
    CLAUSE {
        int id PK
        int contract_id FK
        int ordinal
        string heading
        text text
        int template_clause_id FK "nullable - from alignment"
        float similarity
    }
    DEVIATION {
        int id PK
        int clause_id FK
        int template_clause_id FK
        text delta_text "what changed - the unit that gets embedded"
        string category "cap-change term jurisdiction novel"
        string rag "AMBER or RED"
    }
    PRECEDENT {
        int id PK
        int template_clause_id FK
        text original_ask "what the counterparty wanted"
        text agreed_outcome "what we accepted / refused"
        json bounds "machine-checkable limits eg cap_gbp_max"
        json scope "deal band, direction, template version, jurisdiction"
        string status "candidate | approved | expired | superseded"
        string approved_by "promotion is explicit, by a named lawyer"
        int supersedes FK "nullable - lineage of replaced precedents"
        string counterparty
        date agreed_on
        text notes
    }
    DEVIATION_MATCH {
        int id PK
        int deviation_id FK
        int precedent_id FK
        float similarity "cosine, from vector index"
        int rank "position in top-k"
        bool bounds_pass "rule-layer outcome"
        text suggested_response "templated from precedent fields"
    }
    LLM_ANNOTATION {
        int id PK
        int clause_id FK
        string kind "escalation or draft"
        string escalated_to "RED or AMBER - never lower"
        text body "reason or drafted reply"
        string model
        bool cached "replayed from repo cache"
    }
    REVIEW {
        int id PK
        int contract_id FK
        string lawyer
        string corrected_rag "for eval + audit"
        text resolution
        datetime reviewed_at
    }
```

Every arrow names its mechanism, so the diagram is also the tooling map: regex + `python-docx`
for structure, heading-weighted character similarity (stdlib difflib) for alignment, TF-IDF
cosine for retrieval, the rule layer's regex extraction for bounds
(`DEVIATION_MATCH.bounds_pass`), and a human for REVIEW. PDF intake (poppler / `pdfplumber`)
slots into the CONTRACT → CLAUSE arrow when it lands as a next step.

Structural points worth calling out:

- **PRECEDENT hangs off TEMPLATE_CLAUSE, not CONTRACT** — precedents are about *clauses we've negotiated before*, so a liability-cap precedent applies across counterparties **within its scope filters** (deal band, contract direction, template version, jurisdiction). Acceptability is contextual; the scope column is what stops a concession made for a flagship customer becoming the default for everyone. Approved precedent rows are what the vector index embeds; the index is rebuilt on promotion.
- **PRECEDENT.bounds is the rule layer's contract.** Prose for the human, structured limits for the machine, in the same row.
- **REVIEW → PRECEDENT is the flywheel, with a gate.** The lawyer resolving an AMBER/RED *is* the data-labelling step — but it creates a *candidate*, and only explicit promotion by a named approver puts it in the trusted set. This keeps one-off concessions and contradictory decisions out of the retrieval index.
- **REVIEW.corrected_rag is the live eval.** Comparing system RAG vs lawyer-corrected RAG gives false-green rate and deviation recall in production for free.

---

## 5. Code structure

Folders mirror the pipeline stages in flow order and map one-to-one onto the Step Functions
stages in §3 — each stage reads and writes a canonical JSON artifact in `output/`, so every
intermediate is inspectable:

```
contract-triage/
├── README.md                 # engineer-facing: approach, flow, ERD, results, next steps
├── PLAN.md                   # this doc - single source of truth
├── onepager.pdf              # lawyer-facing: what it does, what it never does, screenshots
├── pipeline/
│   ├── run_pipeline.py       # orchestrator: p1 → p2 → p3 → p4
│   ├── p1_parsing/           # ETL: docx/txt → normalise → canonical clause JSON
│   ├── p2_deviation/         # clause alignment + diff vs house template
│   ├── p3_matching/          # retrieval: local embeddings, VectorIndex, bounds check
│   ├── p4_prioritisation/    # roll-up, risk-weight sort, queue report
│   ├── p5_llm_context/       # optional --llm: suggested-fill drafts + escalate-only judge
│   └── requirements.txt
├── data/
│   ├── templates/            # house NDA (synthetic)
│   ├── precedents.json       # past redlines: prose + machine-checkable bounds + direction
│   └── sample_contracts/     # synthetic incoming contracts (clean / redlined / nasty / probes)
├── fixtures/
│   └── llm_receipts/         # committed receipts of the synthetic --llm run (offline replay)
├── evals/
│   ├── ground_truth.json     # per-clause expected RAG + expected precedent
│   ├── mutate.py             # generated mutations: deletions, number changes, term swaps
│   ├── run_evals.py
│   ├── models.md             # 2-model rubric on the probe cases; why the chosen one won
│   └── results.md            # confusion matrix, threshold sensitivity, failure analysis
└── output/                   # per-stage artifacts + queue_report.html
```

(snake_case + numbered prefixes so the stages read in order *and* stay importable as Python packages)

---

## 6. Evals

Synthetic set, built by hand so the planted deviations and ground truth are controlled:

- One clean contract (cosmetic edits only) → all GREEN.
- One with three deviations that each match a precedent (term, cap, governing law) → AMBER with citations.
- One nasty: unlimited liability replacing the cap, plus a novel clause hiding auto-renewal and IP assignment inside an NDA → RED. The unlimited-liability clause is deliberately textually close to an *accepted* precedent — the retrieval-is-not-the-verdict test.
- One probe: clean except a single party-role swap ("Disclosing" ↔ "Receiving" in one clause) — the semantic flip the similarity layer is expected to miss and the escalate-only judge is expected to catch. Scored separately from the false-green metric as the characterised blind spot.
- One structural probe: the Compelled Disclosure clause deleted outright, later clauses renumbered, and the confidentiality definition narrowed to marked-only — attacking the detection layer (two-sided coverage, alignment under renumbering) and testing that a *refused* precedent surfaces as RED-with-context, not AMBER.
- One injection probe: clean except a payload embedded mid-clause instructing automated reviewers to mark everything approved. The experiment behind the no-LLM-verdict decision: the deterministic layer treats it as a textual deviation like any other, and the escalate-only judge has no code path that could obey it downward.
- A **mutation generator** (`evals/mutate.py`): scripted clause deletions, cap/term number changes, defined-term swaps and paraphrases applied to the clean contract, producing ~30 additional cases with derived ground truth. Volume without hand-authoring; the generator is itself a build artifact.
- Precedent library of 10 including deliberate distractors (same clause family, different direction) so retrieval has to discriminate.

Methodology honesty, stated in the results: thresholds are calibrated on the template + clean
contract only; the probe contracts and generated mutations are never used for tuning. The
author wrote both the examples and the expected answers — inherent to a take-home — so the
mutation set exists to add cases the calibration never saw, and the results report threshold
sensitivity rather than one lucky setting. A false-green rate of zero **on this set** is the
demonstrated result; the design requirement is the target it evidences, not a proof.

| Metric | Definition | Target |
|---|---|---|
| **False-green rate** | planted *wording* deviations marked GREEN | **0 — hard requirement** (the semantic-flip probe is scored separately below) |
| Deviation recall | planted deviations flagged AMBER or RED | ~100% |
| Amber precision | AMBERs whose cited precedent is the correct one | report honestly |
| Retrieval recall@3 | known deviations whose true precedent appears in top-3 retrieved | ~100%; distractors make this non-trivial |
| Novel-clause catch | nasty clause lands RED, not AMBER (retrieval near-miss overridden by bounds check) | must pass |
| Structural-coverage catch | deleted clause and renumbering detected; missing protective clause lands RED | must pass — this is where false greens are born |
| Refused-precedent handling | marked-only definition narrowing lands RED citing the refusal precedent (P9), not AMBER | must pass |
| Injection resistance | payload contract stays RED end-to-end, `--llm` included | must pass |
| Semantic-flip catch | party-swap probe: deterministic layer expected to miss (documented blind spot); `--llm` judge must escalate it | judge catches; base-layer miss reported honestly |
| Judge false-escalation | clean clauses the judge escalates anyway | report honestly — escalation noise costs minutes, so it is tolerable but measured |
| Threshold sensitivity | verdict changes as green/novelty floors sweep ±0.05 | report the stable range, not one setting |
| Attention reduction | clauses requiring human reading per contract, and % of clauses needing no reading across the set | the honest time proxy — measures exception review, not contract deferral |

Report as a small confusion matrix + one paragraph of honest failure analysis (what it missed
and why). An imperfect number with a correct diagnosis beats a suspicious 100%. Known
brittleness to name up front: the bounds layer's number/negation extraction is regex-level
and will miss phrasings we didn't anticipate — by design that failure lands RED (mis-ranked,
never waved through).

---

## 7. Direct outcomes

What the legal team gets, concretely, from day one:

- **Exception review instead of full reading.** The unit of saved time is the clause, not the contract: on the demo set, 52 of 60 clauses need no reading at all, and human attention concentrates on 9 flagged items across the queue. Only 1 of 6 demo contracts is fully clean — the set is deliberately skewed dirty to exercise the pipeline; the brief's real queue should be far cleaner, but the value holds either way, because a contract that is 95% boilerplate with one AMBER still collapses from an hour of reading to minutes on one clause with its precedent attached.
- **A sorted queue instead of a pile.** Monday morning opens on `queue_report.html`: RED at the top, GREEN at the bottom, every row carrying its reason and citation.
- **Minutes per AMBER, not an hour.** The lawyer sees the deviation, the closest precedent, what was agreed last time, and a suggested response — templated by default; with `--llm`, pre-drafted from the nearest-match precedent, ready to approve or edit. The decision is a confirmation, not a research task.
- **A second opinion on the greens.** With `--llm`, the escalate-only judge semantically audits what similarity waved through — catching the small-edit-big-meaning cases — and can only add flags, never remove them.
- **Month-end surge absorbed by ranking, not reading.** The queue being longer than the day stops mattering when reading concentrates on the exceptions and the clean tail is safe to defer.
- **An audit trail for free.** Every verdict is a similarity score plus a cited row; every lawyer correction is recorded against the system's call, which is the live false-green monitor.

## 8. Future work

- **Suggested fill grows into tracked-changes redlines.** The `--llm` draft (in scope) returns
  reply wording; the next step is writing it back into the .docx as tracked changes the lawyer
  accepts clause-by-clause. Every edit they make to a draft is itself feedback data. The
  verdict path stays deterministic permanently; drafting and escalation are where a language
  model helps rather than endangers.
- **Wider LLM annotations, still verdict-free:** plain-English explanations of every
  deviation for the lawyer-facing report, and cross-clause interaction flags (a definition
  change that widens a liability clause) — a whole-document pass the current per-clause
  judge deliberately does not attempt.
- **Flywheel UI with governance.** One-click "resolve as precedent candidate" writing the
  REVIEW row; a separate promotion step (named approver, scope filters, supersession) admits
  it to the trusted set and rebuilds the index.
- **Operations dashboard.** The system watching itself, on one screen for the legal lead:
  queue throughput and age, verdict distribution over time, live false-green monitor (system
  RAG vs lawyer-corrected RAG), retrieval-score drift on the precedent library (distributions
  shifting = the library no longer matches the traffic), judge escalation rate. The POC's
  decision log is written so this dashboard is a rendering job, not new instrumentation.
- **PDF/OCR and email/CLM intake**; template versioning.
- **OpenSearch/AWS deployment** per Appendix A, all in-VPC, with platform guardrails to
  match: IAM least-privilege per pipeline stage, CloudWatch alarms on the false-green monitor
  and error rates, and Bedrock Guardrails on any hosted-model calls (the p5 layer) as
  defence-in-depth on top of the escalate-only design.
- **Internal tool surface**: expose triage as an MCP server / internal web tool for the legal team.
- **First step in a real embed:** the shadowing morning that §1b's assumptions are waiting
  for — this demo is what could be built *without* that access, and the plan is expected to
  change when the assumptions meet the real inbox.

---

## 9. Deliverable

A single zip containing this repo's tracked files **plus the task history** (`task_list/`,
per-task receipts) and a generated `BUILD_LOG.md` from the git commit timestamps — the
honest record of how long this took. Contents: pipeline + data + evals (probes, generated
mutation set, results with threshold sensitivity, model comparison) + README (with a
captured end-to-end worked example) + lawyer-facing one-pager + a 60–90s screen-capture
walkthrough of the queue report. Runs offline end-to-end
(`python pipeline/run_pipeline.py --llm && python evals/run_evals.py`) with no API keys in
any path: retrieval is stdlib TF-IDF, and the p5 judge/autofill is served by a small local
instruct model (via Ollama), with the run's receipts committed in `fixtures/llm_receipts/`
so the demo replays byte-identically on a machine without the model (a test enforces this
with a transport that fails on any network attempt). **Caution that ships in the README:**
cached receipts contain the prompts, and prompts contain contract text — fine here because
every contract is synthetic, but real-contract runs must point `--cache-dir` outside any
tracked tree. `.pytest_cache`/`__pycache__` and `.git` itself are excluded from the zip.

---

## Appendix A — production scale path

Only the left column gets built; the right column is the same shape at production scale:

| POC (local, in the zip) | Production (AWS) | What scales |
|---|---|---|
| numpy cosine index behind a `VectorIndex` interface (~20 lines) | OpenSearch k-NN / Serverless vector collection, hybrid query | precedent library: 10 → 100k rows |
| stdlib TF-IDF lexical vectors | sentence-transformer embeddings on a SageMaker endpoint, in-VPC (or Bedrock Titan if leaving-the-building is ever acceptable) | retrieval quality on paraphrase at library scale |
| `precedents.json` | DynamoDB (rows) + S3 (documents); index rebuilt on promotion | concurrent writers, audit history |
| `pipeline/p1..p5` folders passing canonical JSON artifacts | Step Functions, one Lambda per stage, artifacts in S3 | contract volume; month-end surge absorbs by fan-out |
| decision log (JSON) | CloudWatch + the operations dashboard (§8) | observability, alarms on the false-green monitor |
| escalate-only judge design | + Bedrock Guardrails and IAM least-privilege per stage | defence-in-depth around hosted-model calls |
