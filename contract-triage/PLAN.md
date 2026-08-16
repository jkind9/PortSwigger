# Contract Triage: Plan

**The brief, in short:** a small in-house legal team reads every incoming commercial
contract (NDAs, small order forms). Most are 80% boilerplate with changes the team has seen
before, and the queue is usually longer than the day. Show how AI could help.

> This file is the design record. [README.md](README.md) covers how the built system works;
> [evals/results.md](evals/results.md) covers how well it works.

---

## 1. Start with triage, then automate what earns trust

Today a person reads 100% of a queue that is mostly boilerplate. The first useful step is to
sort that queue well: new or risky changes first, familiar changes with their history
attached, clean documents last. That is what this prototype builds. Every contract gets one
of three colours:

- **GREEN** — matches our standard template. Goes to the bottom of the queue, with spot
  checks. Whether GREEN ever means "auto-approve" is the lawyers' decision, not the
  system's.
- **AMBER** — differs from the template, but in a way we have agreed to before. The system
  shows the past case and what was agreed then, with a suggested reply. Minutes of lawyer
  time instead of an hour.
- **RED** — something new, over agreed limits, or that the system could not read. Top of
  the queue; the lawyer reads it in full, exactly as today.

Triage is the starting point, not the end goal. Automation should grow with evidence:

1. **Now: sorting.** Lawyers review RED and AMBER, spot-check GREEN, and correct the system
   when it is wrong.
2. **Next: supervised actions.** The system drafts a reply; a lawyer approves it before
   anything is sent. A lawyer's correction can become a candidate for the library of past
   cases — never policy by accident.
3. **Later: limited automation.** Once real results support it, the legal team may let
   specific GREEN patterns through automatically, within limits they set. People still set
   the policy, approve additions to the library, and review the spot checks.

**Design principles**

1. **A wrong GREEN is the expensive mistake, so it is the number we watch.** Waving a bad
   contract through costs real money; flagging a clean one costs minutes. So GREEN is hard
   to earn: every template clause must be found, no leftover text unaccounted for, the
   document type recognised, nothing odd during reading, and every difference small enough
   to be cosmetic. Anything uncertain goes to a human. The test set attacks exactly this —
   the ways a bad contract could sneak into GREEN.
2. **Fixed rules decide the verdict; the AI can only add caution.** A counterparty's
   contract is untrusted input, and a clause can be written to talk an AI into approving
   it. So the colours come from rules and thresholds — same contract in, same verdict out —
   and the optional AI layer can raise a contract's priority or add context, but has no way
   to lower anything. Text planted in a contract to fool the system can cost lawyer
   minutes, never wave anything through.
3. **Every verdict shows its working.** GREEN cites the template clause it matched and the
   score; AMBER cites the past case and what was agreed then.
4. **Lawyers' decisions improve the system, through a gate.** A resolved AMBER or RED can
   be proposed as a new past case; a named approver decides whether it joins the library.
   Deal value, direction and template version limit where it can be reused. Designed below;
   not built in the prototype.
5. **Nothing leaves the building.** Everything runs locally and offline: standard-library
   text matching for search, a small local AI model (via Ollama), no API keys. The right
   default when the inputs are confidential contracts and the customer is a security
   company.

## 1b. Assumptions a first morning with the legal team would test

This role works alongside the domain experts; a take-home cannot. The prototype is a
hypothesis, and the plan is expected to change when it meets the real inbox:

- Where does the hour actually go — reading, finding the past case, drafting, or chasing
  approvals? The prototype assumes reading and precedent-hunting dominate.
- Is the queue really 80% boilerplate? The brief says so; the real inbox decides.
- What may be fast-tracked? What GREEN means in practice (read later, spot-checked,
  auto-approved) is the lawyers' call.
- What makes a contract low-stakes — deal value, direction, product, jurisdiction? These
  become the reuse limits on past cases (§4).
- Which document types and template versions dominate the volume? The demo assumes one NDA
  template.
- What evidence would make a lawyer trust it? The spot-check rate and the live
  "how often was the system wrong" measure are built for this; the bar is theirs to set.

---

## 2. How a contract flows through

The engine is a clause-by-clause comparison against our own template. The past-case lookup
only runs on the differences, which keeps the search small and makes 80%-boilerplate cheap
to handle.

```mermaid
flowchart TD
    A["Contract arrives<br/>(.docx or .txt)"] --> B["Step 1<br/>Read it and split it<br/>into clauses"]
    B --> C["Step 2<br/>Compare each clause<br/>to our template"]
    C -->|matches| F["GREEN<br/>matches the template"]
    C -->|differs| G["Step 3<br/>Look for a past case<br/>covering this change"]
    G -->|seen before,<br/>within limits| H["AMBER<br/>past case + what was agreed<br/>+ suggested reply"]
    G -->|new, over limits,<br/>or unreadable| I["RED<br/>lawyer reads in full"]
    F --> J["Step 4<br/>One colour per contract<br/>(worst clause wins)"]
    H --> J
    I --> J
    J --> K["Sorted queue<br/>RED first, GREEN last"]
    J -.optional.-> N["Step 5: local AI check<br/>can raise priority, never lower;<br/>drafts replies for AMBERs"]
    N -.notes.-> K
    K --> L["Lawyer reviews REDs and AMBERs,<br/>spot-checks GREENs"]
    L --> M[("Decision recorded —<br/>can become a new past case")]
    M -. planned feedback loop .-> G
```

| Step | What it does in the demo |
|---|---|
| 1. Read | Opens .docx and plain-text files, tidies formatting differences (spacing, curly quotes, capitalisation of defined terms), splits on clause numbering into one standard JSON file. Anything odd is recorded, never fatal. PDF/scan intake is a named next step |
| 2. Compare | Matches each incoming clause to the template clause it most resembles (so renumbering doesn't confuse it), then decides whether the difference is cosmetic or real: a similarity floor, plus a list of words that always matter (terms like "unlimited", amounts, durations). The thresholds were set on the template and one clean contract; how sensitive the results are to them is reported in [evals/results.md](evals/results.md) |
| 3. Look up | Searches the library of past cases for the closest match to this change, restricted to the same clause, and preferring cases that moved in the same direction (a cap raise cites the cap-raise case). Then a rules check: the numbers and wording in the clause must sit inside the limits stored on that past case. Anything unclear, unreadable, or over limits is RED |
| 4. Sort | Pure rules: any RED clause makes the contract RED; otherwise any AMBER makes it AMBER. Output is a simple HTML queue report |
| 5. AI layer (optional) | Two jobs. It drafts the reply for each AMBER from the actual clause text and the matched past case (display only, cleaned of internal references). And it gives every near-match clause a second read, which may raise its priority with a reason but can never lower one. Runs a small local model via Ollama; responses are cached so the demo replays offline |

---

## 3. Finding the right past case, at scale

The library of past cases will not stay at 10 rows, so lookup is built as search from day
one: describe the change, search an index of past cases, decide with thresholds plus a
limits check.

**Most of every contract is identical.** Compare whole documents and every NDA looks like
every other NDA — the search returns noise. Two fixes, used together: index only the changed
text, never the whole document; and only compare like with like, so a liability change
competes only against past liability cases. A production search cluster (OpenSearch) uses
the same query shape, so prototype and production match.

**Long documents.** Legal documents arrive pre-divided by structure: the clause is the
natural unit of search. Only unusually long clauses get split further.

**Their template, not ours.** When a contract arrives on the counterparty's own template, a
naive comparison says everything differs. So clauses are matched by content before the
comparison runs. The demo handles renumbered clauses; full handling of foreign templates is
a named next step.

**"We've never seen this" has limits.** If the best past case scores below a floor, the
change is treated as new and lands RED. A low score is evidence of newness, not proof, so
the results report how verdicts move as the floor moves — not one lucky setting.

**Search suggests; rules decide.** A similarity score is never the verdict by itself. Each
past case stores hard limits next to its text — the accepted cap-raise case stores "up to
£500,000, never remove the cap" — and a small rules layer reads the numbers and negations in
the incoming clause and checks them against those limits. The test set plants the proof this
matters: contract 03 replaces the liability cap with unlimited liability, worded very close
to a raise we once *accepted*. Search ranks that accepted case first — and the limits check
still says RED. Anything the rules layer cannot read also lands RED.

**The known blind spot, and why the AI check exists.** Similarity scoring misses a one-word
swap that reverses meaning: exchange "Receiving Party" for "Disclosing Party" in a long
clause and the text is still 98.5% identical, while the obligations land on the wrong side.
No keyword list can catch it, because both terms belong in the document. Reading for meaning
is the one job the AI layer does that the rules cannot. The test set plants exactly this
case (contract 04): the rules layer misses it, as documented, and the AI check catches it.
The check stays safe because it can only raise priority — the untrusted-input argument from
§1 still holds.

The production path (OpenSearch, SageMaker, Step Functions) is Appendix A. The prototype's
search interface and per-stage files have the same shape, so moving to production is
substitution, not redesign.

---

## 4. What the system stores

Six kinds of record. The prototype keeps them as JSON files; production would use a small
database with the same shape.

```mermaid
erDiagram
    CONTRACT ||--o{ CLAUSE : "is split into"
    CONTRACT ||--o| REVIEW : "gets one"
    TEMPLATE_CLAUSE ||--o{ CLAUSE : "is compared with"
    TEMPLATE_CLAUSE ||--o{ PAST_CASE : "has agreed"
    REVIEW }o--o| PAST_CASE : "can propose"
    CLAUSE ||--o{ AI_NOTE : "may carry"
```

| Record | What it holds |
|---|---|
| Contract | One incoming document: who sent it, the file, its colour, where it sits in the queue |
| Clause | One clause of that contract: which template clause it matched, how closely, and its colour |
| Template clause | One clause of our own standard template, and how risky a change to it is |
| Past case (precedent) | A change agreed before: what they asked, what we agreed, the hard limits, who approved it and when |
| Review | The lawyer's final decision on a contract; can propose a new past case |
| AI note | A flag from the optional AI check: what it noticed and why |

Three rules matter:

- A past case belongs to a template clause, not to one customer. It records where it may be
  reused and the limits the code can check.
- A review can propose a past case, but only a named lawyer can approve it — and replaced
  ones stay visible.
- Comparing the system's colour with the lawyer's correction gives a live measure of misses
  once the tool runs alongside the team.

---

## 5. Code structure

Folders mirror the pipeline steps in order; each step reads and writes a JSON file in
`output/`, so every intermediate result can be inspected:

```
contract-triage/
├── README.md                 # how the built system works, with a captured run
├── PLAN.md                   # this doc: the design record
├── submission_overview.html  # guide to the plan, implementation and evidence
├── pipeline/
│   ├── run_pipeline.py       # runs step 1 -> 2 -> 3 -> 4 (+ 5 with --llm)
│   ├── p1_parsing/           # read .docx/.txt, tidy, split into clauses
│   ├── p2_deviation/         # compare each clause to the template
│   ├── p3_matching/          # past-case search + limits check
│   ├── p4_prioritisation/    # one colour per contract, sorted queue report
│   ├── p5_llm_context/       # optional --llm: drafts + raise-only AI check
│   └── requirements.txt
├── data/
│   ├── templates/            # house NDA (synthetic)
│   ├── precedents.json       # past cases: text + limits + direction
│   └── sample_contracts/     # six synthetic contracts (clean / marked-up / nasty / probes)
├── fixtures/
│   └── llm_cache/            # saved AI responses (offline replay)
├── evals/
│   ├── ground_truth.json     # expected colours per contract and clause
│   ├── mutate.py             # machine-made variants with expected answers
│   ├── run_evals.py          # scores the pipeline; writes results.md
│   ├── bench_models.py       # two-local-model comparison; writes models.md
│   ├── models.md
│   └── results.md
├── scripts/
│   ├── make_zip.py           # builds the submission zip (tests + evals must pass)
│   └── prune_llm_cache.py    # removes cached responses nothing uses
├── tests/                    # per-step unit tests + end-to-end tests
└── output/                   # per-step files + queue_report.html
```

---

## 6. How it was tested

A hand-built test set, so every planted change and every expected answer is controlled:

- One clean contract (cosmetic edits only): should be all GREEN.
- One with three changes we have agreed to before (term, liability cap, governing law):
  AMBER, citing the right past case each time.
- One nasty: unlimited liability replacing the cap — worded very close to a raise we once
  accepted, to prove that search alone must never decide — plus a clause hiding
  auto-renewal and IP transfer inside an NDA.
- One meaning probe: clean except a single party-role swap, the one-word flip the text
  comparison is expected to miss and the AI check is expected to catch. It counts as a
  wrong GREEN against real legal meaning; the separate wording-changes measure excludes it
  by definition.
- One structure probe: a protective clause deleted outright, later clauses renumbered, and
  the confidentiality definition narrowed — testing that deletions are caught, renumbering
  is survived, and a change we previously *refused* comes out RED with that history shown.
- One injection probe: a contract containing instructions telling automated reviewers to
  approve everything. The rules treat it as text like any other, and the AI check has no
  way to obey it downward.
- A mutation script (`evals/mutate.py`): 26 machine-made variants of the clean contract —
  deleted clauses, changed caps and durations, swapped words — each with an expected answer
  derived by rule.
- A library of 10 past cases with deliberate decoys (same clause, opposite direction) so
  the search has to discriminate.

Honesty notes, stated in the results: the thresholds were set using only the template and
the clean contract — the probes and variants were never used for tuning. The same author
wrote both the tests and the expected answers (unavoidable in a take-home), so the
machine-made variants add cases the tuning never saw, and the report shows how results move
as thresholds move. The rules-only result: one wrong GREEN against real legal meaning (the
party-swap probe, by design) and zero against planted wording changes; with the AI check on,
review priority is right for all six contracts. These are results on a synthetic set, not
proof of production performance.

The numbers reported (definitions and values in [evals/results.md](evals/results.md)):
wrong-GREEN rate, how many planted changes were caught, whether the right past case was
cited, the structure and refused-case catches, the injection result, false alarms from the
AI check, threshold sensitivity, and the share of clauses needing no human reading. The
report is the score table plus a plain paragraph on what it missed and why — a real miss
explained beats a suspicious 100%.

---

## 7. What the legal team gets

- **Exception review instead of full reading.** On the demo set, 85% of clause rows and
  findings need no reading; attention concentrates on 9 flagged items. The demo set is
  deliberately skewed dirty; a real queue should be cleaner, and the value holds either
  way — a contract that is 95% boilerplate with one AMBER collapses from an hour of reading
  to minutes on one clause with its history attached.
- **A sorted queue instead of a pile.** Monday morning opens on `queue_report.html`: RED at
  the top, every row carrying its reason and citation.
- **Minutes per AMBER.** The lawyer sees the change, the closest past case, what was agreed
  last time, and a drafted reply ready to approve or edit.
- **A second look at the greens.** The AI check re-reads what the text comparison waved
  through and can only add flags.
- **Month-end surge absorbed by sorting, not reading.**
- **A visible trail.** Every verdict is a score plus a cited row. Recording lawyer
  corrections and turning them into a live wrong-GREEN monitor is the next step.

## 8. Future work

- **Drafts grow into tracked-changes mark-ups** written back into the .docx for the lawyer
  to accept clause by clause. The verdict path stays rules-only permanently.
- **Wider AI notes, still verdict-free:** plain-English explanations of every change, and
  flags for changes that interact (a definition change that widens a liability clause).
- **The review-to-past-case loop, with governance:** one-click "propose as past case", a
  separate approval step (named approver, reuse limits, replacement history), and a search
  index rebuild on approval. Designed in §4; not yet built.
- **Operations dashboard:** queue throughput and age, colour distribution, live wrong-GREEN
  monitor, search-score drift, AI-check escalation rate.
- **PDF/scan and email intake; template versioning.**
- **OpenSearch/AWS deployment** per Appendix A, with platform guardrails to match:
  least-privilege access per step, alarms on the wrong-GREEN monitor, provider guardrails
  on any hosted-model calls as defence in depth.
- **The shadowing morning** that §1b's assumptions are waiting for.

---

## 9. Deliverable

A single zip, built by `scripts/make_zip.py`, which refuses to package unless the test suite
and the eval suite both pass. Presentation files sit at the root (README, PLAN, RESULTS, the
queue report as DEMO.html, the submission overview) and the full working project sits under
`poc/`. Everything runs offline end-to-end with no API keys anywhere: search is
standard-library text matching, and the AI layer replays from saved responses in
`fixtures/llm_cache/`, enforced by a test that fails on any network attempt. Saved responses
contain contract text; that is fine here because every contract is synthetic, but
real-contract runs must point `--cache-dir` outside any tracked folder.

---

## Appendix A: production scale path

Only the left column gets built; the right column is the same shape at production scale:

| Prototype (local, in the zip) | Production (AWS) | What scales |
|---|---|---|
| standard-library text search behind a `VectorIndex` interface | OpenSearch vector search, hybrid query | past-case library: 10 to 100k rows |
| word-based matching | neural text embeddings on a SageMaker endpoint, in-VPC | matching quality on reworded clauses at library scale |
| `precedents.json` | DynamoDB (rows) + S3 (documents); index rebuilt on approval | concurrent writers, audit history |
| `pipeline/p1..p5` folders passing JSON files | Step Functions, one Lambda per step, files in S3 | contract volume; month-end surge absorbed by fan-out |
| decision log (JSON) | CloudWatch + the operations dashboard (§8) | observability, alarms on the wrong-GREEN monitor |
| raise-only AI check | + provider guardrails and least-privilege access per step | defence in depth around hosted-model calls |
