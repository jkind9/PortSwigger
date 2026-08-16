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
    E -->|deviation| G["Precedent matcher<br/>LLM + precedent library in context"]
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
| Parse | `python-docx` / `pdfplumber`; segment on clause numbering + headings | Normalise whitespace, quotes, defined-term casing before comparison |
| Type ID | One cheap LLM call (or filename heuristic in demo) | Only exists to pick the right template — not a stage worth engineering |
| Diff | Normalised exact match → fuzzy similarity (rapidfuzz / TF-IDF); below threshold ⇒ deviation | Deliberately simple; the demo shows the shape, not a parsing product |
| Precedent match | Single LLM call: deviation text + template clause + precedent library (JSON, 5–6 rows) → verdict, closest precedent, suggested response | Structured JSON output; temperature 0 |
| Roll-up | Pure rules: any RED → RED; else any AMBER → AMBER; else GREEN | Ambers sortable by clause `risk_weight` (liability > notice period) |
| Queue | CSV / simple HTML report, sorted RED → AMBER → GREEN | Answers the actual stated pain: "the queue is longer than the day" |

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
| Novel-clause catch | nasty clause lands RED, not AMBER | must pass |
| Time proxy | % of clauses auto-greened on the clean contract | shows the 80% claim |

Report as a small confusion matrix + one paragraph of honest failure analysis (what it missed and why). An imperfect number with a correct diagnosis beats a suspicious 100%.

---

## 5. Scope: demo vs production

**In the demo zip:** parser, diff, precedent matcher (one LLM call), roll-up, sorted-queue output, eval harness + results, README, lawyer-facing one-pager (PDF).

**Explicitly out, listed as next steps:** email/CLM intake integration; template versioning; redline generation back into tracked-changes .docx; drift monitoring on the precedent library; on-prem/local-model deployment for confidentiality (contracts never leave the building — worth one line, it will land with a security company); exposing the triage as an internal tool/MCP server for the legal team.

**First step in a real embed (say this in the README):** shadow the lawyers for a morning before writing any code — this demo is what could be built *without* that access. Watch where they actually spend the hour, and check the 80%-boilerplate claim against their real inbox.

---

## 6. Zip structure

```
contract-triage/
├── README.md                 # engineer-facing: approach, flow, ERD, results, next steps
├── onepager.pdf              # lawyer-facing: what it does, what it never does, screenshots
├── code/
│   ├── triage.py             # pipeline: parse → type → diff → precedent → roll-up → queue
│   ├── prompts.py            # precedent-matcher prompt (structured JSON out)
│   └── requirements.txt
├── data/
│   ├── templates/            # house NDA + order form (synthetic)
│   ├── precedents.json       # 5–6 past redlines with agreed outcomes
│   └── sample_contracts/     # the synthetic incoming contracts
├── evals/
│   ├── ground_truth.json
│   ├── run_evals.py
│   └── results.md            # confusion matrix + failure analysis
└── output/
    └── queue_report.html     # the prioritised queue a lawyer would open Monday morning
```
