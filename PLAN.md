# Contract Triage — Planning Doc

**Task:** To help us get to know you better - your thinking, creativity, how you bring ideas to life, and your likely fit for the AI Pioneer role - we'd like you to complete a short task as part of your application. Like a lot of companies, our small in-house legal team gets a steady stream of low-stakes, fairly standard commercial contracts to review - mutual NDAs, small customer order forms, that kind of thing. Most are 80% boilerplate. Where we do get redlines and requests for amends, they're usually questions and edits we've seen before. Right now, every single contract still gets read by a person, and the queue is usually longer than the day. When we reach the end of month or end of quarter, and have lots of sales activity, it can get overwhelming. Your task: Please show us how AI could help with this. How you choose to approach this is completely up to you. Please submit your response as a single zipped file.

**Timebox:** ~30–60 min build. This doc is the plan; the zip is code + samples + evals + README + lawyer-facing one-pager.

---

## 1. Framing: triage, not automation

The problem is not "review contracts with AI." The problem is **a human currently reads 100% of a queue that is 80% boilerplate**. So the system's job is to sort, not to sign:

- **GREEN** — matches the house template. Skip to the bottom of the queue / auto-approve pile (with audit sampling).
- **AMBER** — deviates from template, but the deviation matches a known precedent. Surface the precedent and the previously agreed outcome as a suggested response. Minutes of lawyer time, not an hour.
- **RED** — novel clause, no precedent. Top of the queue; the lawyer reads it properly, exactly as today.

**Design principles**

1. **Asymmetric errors.** A false GREEN (bad contract waved through) is expensive; a false AMBER/RED just costs minutes. Tune for recall on deviations; a false-green rate of zero is the hard requirement. Evals must measure this explicitly.
2. **Every verdict is explainable.** GREEN cites the matching template clause; AMBER cites the precedent ("Clause 7 liability cap — closest precedent: Acme 2025, accepted at £500k"). No unexplained scores.
3. **The lawyer's decision feeds back.** Every human resolution of an AMBER/RED becomes a new precedent row. The system gets better at exactly the rate the team uses it — the flywheel is the product.
4. **Nothing leaves the building without a human.** No auto-send, no auto-sign. The output is a sorted queue and per-contract reports.

---

## 2. Pipeline flow

The clause-level **diff against the house template is the engine**. Precedent matching only runs on deviations, which keeps LLM context tiny (whole precedent library fits in one prompt) and makes 80%-boilerplate cheap.

```mermaid
flowchart TD
    A["Intake<br/>.docx / .pdf"] --> B["Parse & segment<br/>into numbered clauses"]
    B --> C{"Identify type<br/>NDA / order form"}
    C --> D["Select house template<br/>for that type"]
    D --> E["Clause-level diff<br/>vs template"]
    E -->|matches template| F["GREEN<br/>cites template clause"]
    E -->|deviation| G["Precedent matcher<br/>embedding retrieval + bounds check"]
    G -->|known deviation| H["AMBER<br/>closest precedent + agreed outcome<br/>+ suggested response"]
    G -->|novel clause| I["RED<br/>no precedent - lawyer reads"]
    F --> J["Contract roll-up<br/>any RED = RED, else any AMBER = AMBER"]
    H --> J
    I --> J
    J --> K["Prioritised queue<br/>RED first, GREEN last"]
    K --> L["Lawyer reviews<br/>AMBER/RED + samples GREEN"]
    L --> M[("Decision recorded<br/>as new precedent")]
    M -. feedback flywheel .-> G
```

**Stage notes**

| Stage | Approach (demo) | Notes |
|---|---|---|
| Parse (ETL) | `python-docx` + plain-text intake → normalise (whitespace, smart quotes, defined-term casing) → segment on clause numbering → **canonical clause JSON** | The canonical JSON is the contract between stages; every later stage consumes it. PDF/OCR intake is a named next step |
| Type ID | Filename/keyword heuristic | Only exists to pick the right template — not a stage worth engineering |
| Diff | Normalised exact match → fuzzy similarity (rapidfuzz / TF-IDF); below threshold ⇒ deviation | Deliberately simple; the demo shows the shape, not a parsing product |
| Precedent match | **Retrieve, then rules.** Embed the deviation delta (local sentence-transformers) → top-k from precedent vector index, hard-filtered by template clause → similarity threshold + structured bounds check → AMBER (cite precedent, templated suggested response) or RED | Fully deterministic; no LLM in the verdict path — see §2b. Ambiguity breaks upward to RED (fail closed) |
| Roll-up | Pure rules: any RED → RED; else any AMBER → AMBER; else GREEN | Ambers sortable by clause `risk_weight` (liability > notice period) |
| Queue | CSV / simple HTML report, sorted RED → AMBER → GREEN | Answers the actual stated pain: "the queue is longer than the day" |

---

## 2b. Embedding retrieval design (the RAG engine)

The precedent library will not stay at 6 rows, so precedent matching is built as retrieval
from day one: embed the deviation, search a vector index of past precedents, and decide
AMBER/RED from similarity thresholds plus a structured bounds check. **No LLM sits in the
verdict path.** Three reasons, in order: (1) a counterparty contract is *untrusted input* —
an LLM judge is a prompt-injection surface, and a clause can be written to talk a model into
waving it through; (2) thresholds are deterministic, reproducible and auditable — the same
contract always gets the same verdict, and every verdict is a number plus a cited row;
(3) the whole pipeline runs offline with zero API keys. Where a language model could help
later — drafting the reply wording from a retrieved precedent — it is display-only and
verdict-free, and stays a next step.

**The boilerplate-dominance problem (static contract bias).** Contracts are ~80% identical
boilerplate, so naive embeddings collapse: every NDA sits next to every other NDA and
similarity search discriminates on nothing. Two mitigations, used together:

1. **Embed the delta, not the document.** The unit indexed and queried is the *deviation* —
   the changed text plus a short diff summary — never the whole contract or even the whole
   clause. What matters for precedent matching is what changed, not what is.
2. **Hybrid search: metadata filter before k-NN.** Every precedent row carries its
   `template_clause_id`; retrieval hard-filters to the same clause family before vector
   ranking, so liability precedents only compete against liability deviations. This is
   exactly the OpenSearch hybrid-query idiom, so POC and production share one shape.

**Long documents / windowing.** Legal documents come pre-chunked by structure: the clause is
the natural retrieval unit, and fixed-token windowing is the wrong default. Only clauses that
exceed the embedding context get sub-windowed (sentence-boundary splits with overlap;
similarities max-pooled back to clause level).

**Counterparty paper.** When a contract arrives on *their* template, textual diff-vs-template
degrades (everything "deviates"). Embedding-based clause alignment — nearest template clause
by semantic similarity — maps their clause structure onto ours before the diff runs. Demo
handles the renumbering case (contract 03's clause 11); full counterparty-paper handling is a
named next step.

**Novelty detection falls out for free.** If the best retrieved precedent scores below a
similarity floor, the deviation is out-of-distribution → RED. The same index that powers
AMBER suggestions is the anomaly detector for RED. The floor is calibrated on the eval set.

**Retrieval proposes, rules dispose.** Similarity is never the verdict on its own. Each
precedent carries machine-checkable bounds alongside its prose (e.g. the accepted-cap-raise
precedent stores `{cap_max: 500000, cap_removal: "never"}`); after retrieval, a small
deterministic rule layer extracts the numbers/negations from the deviation and checks them
against the matched precedent's bounds. The eval set plants the proof this layer is needed:
contract 03's unlimited-liability clause is textually close to precedent P3 (an *accepted*
cap raise to £500k) — retrieval ranks P3 top-1, and the bounds check must still return RED
because P3 forbids removing the cap. A similarity score alone amber-waves exactly the clause
that matters most. Anything the rule layer can't parse breaks upward to RED — fail closed.
Note the asymmetry safety net underneath: a deviation can only ever be AMBER or RED, so a
wrong call here mis-ranks the queue; it can never wave a bad contract through as GREEN.

**POC → AWS mapping** (stated in the README; only the left column gets built):

| POC (local, in the zip) | Production (AWS) |
|---|---|
| numpy cosine index behind a `VectorIndex` interface (~20 lines) | OpenSearch k-NN / Serverless vector collection, hybrid query |
| `sentence-transformers` model, runs offline | Bedrock Titan Embeddings or a SageMaker endpoint, in-VPC |
| `precedents.json` | DynamoDB (rows) + S3 (documents), index rebuilt on write |
| `pipeline/p1..p4` stage folders passing canonical JSON artifacts | Step Functions pipeline, one Lambda per stage, artifacts in S3 |

The entire pipeline runs in-house and offline — no API keys, nothing leaves the building.
For a security company that is not a footnote; it is a requirement.

---

## 3. Data model (ERD)

```mermaid
erDiagram
    CONTRACT_TYPE ||--o{ CONTRACT : classifies
    CONTRACT_TYPE ||--o{ TEMPLATE : has
    TEMPLATE ||--|{ TEMPLATE_CLAUSE : contains
    CONTRACT ||--|{ CLAUSE : "parsed into"
    TEMPLATE_CLAUSE ||--o{ CLAUSE : "matched to"
    CLAUSE ||--o| DEVIATION : "may raise"
    TEMPLATE_CLAUSE ||--o{ PRECEDENT : "accumulates"
    DEVIATION ||--o{ DEVIATION_MATCH : "scored against"
    PRECEDENT ||--o{ DEVIATION_MATCH : "candidate for"
    CONTRACT ||--o| REVIEW : "resolved by"
    REVIEW ||--o{ PRECEDENT : "creates new"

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
        int template_clause_id FK "nullable"
        float similarity
    }
    DEVIATION {
        int id PK
        int clause_id FK
        int template_clause_id FK
        text diff_summary
        string category "cap-change term jurisdiction novel"
        string rag "AMBER or RED"
    }
    PRECEDENT {
        int id PK
        int template_clause_id FK
        text original_ask "what the counterparty wanted"
        text agreed_outcome "what we accepted / refused"
        string counterparty
        date agreed_on
        text notes
    }
    DEVIATION_MATCH {
        int id PK
        int deviation_id FK
        int precedent_id FK
        float similarity
        text suggested_response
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

Key structural points worth calling out in the README:

- **PRECEDENT hangs off TEMPLATE_CLAUSE, not CONTRACT** — precedents are about *clauses we've negotiated before*, so a liability-cap precedent applies to every future contract that touches that clause, regardless of counterparty.
- **REVIEW → PRECEDENT is the flywheel.** The lawyer resolving an AMBER/RED *is* the data-labelling step; no separate annotation effort.
- **REVIEW.corrected_rag is the live eval.** Comparing system RAG vs lawyer-corrected RAG gives false-green rate and deviation recall in production for free.

---

## 4. Evals

Synthetic set (built by hand, ~30 min of the budget is fine to spend here — it's the differentiator):

- 6–10 synthetic contracts: at least one clean (all-green), several with **planted deviations that match precedents**, one with a **planted novel/nasty clause** (e.g. unlimited liability, silent auto-renewal), one order form among the NDAs.
- Ground truth per clause recorded in `evals/ground_truth.json`.

| Metric | Definition | Target |
|---|---|---|
| **False-green rate** | planted deviations marked GREEN | **0 — hard requirement** |
| Deviation recall | planted deviations flagged AMBER or RED | ~100% |
| Amber precision | AMBERs whose cited precedent is the correct one | report honestly |
| Novel-clause catch | nasty clause lands RED, not AMBER (retrieval near-miss overridden by bounds check) | must pass |
| Retrieval recall@3 | planted known deviations whose true precedent appears in top-3 retrieved | ~100%; distractor precedents in the library make this non-trivial |
| Time proxy | % of clauses auto-greened on the clean contract | shows the 80% claim |

Report as a small confusion matrix + one paragraph of honest failure analysis (what it missed and why). An imperfect number with a correct diagnosis beats a suspicious 100%.

---

## 5. Scope: demo vs production

**In the demo zip:** parsing/ETL stage (docx + txt → canonical clause JSON), deviation stage (alignment + diff), matching stage (local embeddings + vector index + bounds check), prioritisation stage (roll-up + queue report), eval harness + results, README, lawyer-facing one-pager (PDF). Runs offline, no API keys.

**Explicitly out, listed as next steps:** PDF/OCR intake; email/CLM intake integration; template versioning; LLM-drafted reply wording (display-only, verdict-free — never in the verdict path, which stays deterministic); redline generation back into tracked-changes .docx; drift monitoring on the precedent library; OpenSearch/AWS deployment per the §2b mapping; exposing the triage as an internal tool/MCP server for the legal team.

**First step in a real embed (say this in the README):** shadow the lawyers for a morning before writing any code — this demo is what could be built *without* that access. Watch where they actually spend the hour, and check the 80%-boilerplate claim against their real inbox.

---

## 6. Zip structure

Folders mirror the pipeline stages in flow order (and map one-to-one onto the Step Functions
stages in §2b — each stage reads and writes a canonical JSON artifact in `output/`):

```
contract-triage/
├── README.md                 # engineer-facing: approach, flow, ERD, results, next steps
├── PLAN.md                   # this doc; the repo's commit history doubles as the build log
├── onepager.pdf              # lawyer-facing: what it does, what it never does, screenshots
├── pipeline/
│   ├── run_pipeline.py       # orchestrator: p1 → p2 → p3 → p4
│   ├── p1_parsing/           # ETL: docx/txt → normalise → canonical clause JSON
│   ├── p2_deviation/         # clause alignment + diff vs house template
│   ├── p3_matching/          # RAG: local embeddings, vector index, bounds check
│   ├── p4_prioritisation/    # RAG roll-up, risk-weight sort, queue report
│   └── requirements.txt
├── data/
│   ├── templates/            # house NDA (synthetic)
│   ├── precedents.json       # past redlines: prose + machine-checkable bounds
│   └── sample_contracts/     # the synthetic incoming contracts
├── evals/
│   ├── ground_truth.json
│   ├── run_evals.py
│   └── results.md            # confusion matrix + failure analysis
└── output/                   # per-stage artifacts + queue_report.html
    └── queue_report.html     # the prioritised queue a lawyer would open Monday morning
```
