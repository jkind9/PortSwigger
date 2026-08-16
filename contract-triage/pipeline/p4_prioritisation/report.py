"""queue_report.html: the artifact a lawyer opens Monday morning.

Self-contained (inline CSS, no external requests). Initial results are the
deterministic system's; p5 annotations render as a visually distinct
"additional model check" that can only ever ADD caution.
"""
from __future__ import annotations

import html

from .rollup import effective_rag

_RAG_COLOURS = {"GREEN": "#1a7f37", "AMBER": "#b58900", "RED": "#c0392b"}

_CSS = """
:root { --ink:#17212b; --muted:#62707d; --line:#dfe4e8; --paper:#fff;
        --red:#c7352b; --amber:#9a6700; --green:#18794e; --orange:#f3653b; }
* { box-sizing:border-box; }
body { margin:0; background:#f3f5f6; color:var(--ink);
       font-family:-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
.masthead { padding:3.4rem max(1.25rem, calc((100vw - 72rem) / 2)); background:#17212b; color:#fff; }
.eyebrow { margin:0 0 .55rem; color:#ff8058; font-size:.75rem; font-weight:750;
           letter-spacing:.14em; text-transform:uppercase; }
h1 { margin:0; font-size:clamp(2rem, 5vw, 3.5rem); letter-spacing:-.045em; }
.sub { max-width:48rem; margin:.8rem 0 0; color:#c6d0d8; font-size:1.05rem; line-height:1.55; }
main { max-width:72rem; margin:0 auto; padding:2rem 1.25rem 4rem; }
.legend { display:flex; flex-wrap:wrap; gap:.65rem 1.2rem; margin-bottom:1.3rem;
          color:var(--muted); font-size:.86rem; }
.legend b { color:var(--ink); }
.bucket { margin:.9rem 0; border:1px solid var(--line); border-radius:14px;
          background:var(--paper); box-shadow:0 4px 18px rgba(23,33,43,.04); overflow:hidden; }
.bucket > summary { display:grid; grid-template-columns:auto 1fr auto auto; gap:1rem; align-items:center;
                    padding:1.1rem 1.25rem; cursor:pointer; list-style:none; }
.bucket > summary::-webkit-details-marker { display:none; }
.bucket > summary::after { content:'+'; width:1.8rem; height:1.8rem; display:grid; place-items:center;
                           border:1px solid var(--line); border-radius:50%; font-size:1.2rem; }
.bucket[open] > summary::after { content:'-'; }
.bucket-mark { width:.8rem; height:2.8rem; border-radius:99px; }
.bucket-red .bucket-mark { background:var(--red); }
.bucket-amber .bucket-mark { background:var(--amber); }
.bucket-green .bucket-mark { background:var(--green); }
.bucket-title { display:block; font-size:1.08rem; font-weight:750; }
.bucket-desc { display:block; margin-top:.16rem; color:var(--muted); font-size:.86rem; }
.bucket-count { color:var(--muted); font-weight:650; white-space:nowrap; }
.bucket-body { display:grid; gap:.8rem; padding:0 1rem 1rem; border-top:1px solid #edf0f2; }
.contract { margin-top:.8rem; padding:1rem; border:1px solid var(--line); border-radius:10px; background:#fff; }
.contract-head { display:flex; flex-wrap:wrap; justify-content:space-between; gap:.7rem; align-items:flex-start; }
.contract-title { display:flex; gap:.7rem; align-items:flex-start; }
.pos { color:var(--muted); font-size:.82rem; font-variant-numeric:tabular-nums; padding-top:.18rem; }
h2 { margin:0; font-size:1.02rem; }
.filename { display:block; margin-top:.18rem; color:var(--muted); font: .78rem Consolas, monospace; }
.verdicts { display:flex; flex-wrap:wrap; gap:.35rem; align-items:center; }
.verdict-label { color:var(--muted); font-size:.76rem; }
.badge { display:inline-block; padding:.18rem .55rem; border-radius:99px; color:#fff;
         font-size:.72rem; font-weight:750; letter-spacing:.025em; }
.why { margin-top:.75rem; padding:.65rem .8rem; border-radius:7px; background:#f5f7f8;
       color:#34424e; font-size:.88rem; }
.why b { display:block; margin-bottom:.12rem; color:var(--ink); font-size:.72rem;
         letter-spacing:.06em; text-transform:uppercase; }
.precedent { margin-top:.65rem; padding:.7rem .8rem; border-left:3px solid var(--amber); background:#fff8e8;
             font-size:.84rem; }
.precedent b { display:block; margin-bottom:.2rem; color:#765000; }
.model-note { margin-top:.65rem; padding:.75rem .85rem; border-radius:8px; font-size:.86rem; }
.model-note b { display:block; margin-bottom:.22rem; font-size:.76rem; letter-spacing:.025em; }
.model-draft { background:#f3ecff; border:1px solid #dfd0ff; }
.model-draft b { color:#5b35a8; }
.model-check { background:#eaf3ff; border:1px solid #c8def7; }
.model-check b { color:#235d98; }
.model-error { background:#f5f7f8; border:1px solid var(--line); }
.clauses { margin-top:.75rem; border-top:1px solid var(--line); padding-top:.65rem; }
.clauses summary { cursor:pointer; color:#315c75; font-size:.84rem; font-weight:650; }
table { width:100%; margin-top:.6rem; border-collapse:collapse; font-size:.8rem; }
th, td { padding:.5rem .45rem; border-bottom:1px solid #edf0f2; text-align:left; vertical-align:top; }
th { color:var(--muted); font-size:.7rem; letter-spacing:.04em; text-transform:uppercase; }
.reason { color:#52616e; }
@media (max-width:650px) {
  .masthead { padding-top:2.4rem; padding-bottom:2.4rem; }
  .bucket > summary { grid-template-columns:auto 1fr auto; }
  .bucket-count { grid-column:2; }
  .contract-head { display:block; }
  .verdicts { margin-top:.6rem; }
  th:nth-child(3), td:nth-child(3) { display:none; }
}
"""


def _badge(rag: str) -> str:
    return f'<span class="badge" style="background:{_RAG_COLOURS[rag]}">{rag}</span>'


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def render_report(queue: dict, results: list[dict], annotations: dict | None = None) -> str:
    by_contract = {r["contract"]: r for r in results}
    ann_by_contract = annotations or {}
    cards_by_rag = {"RED": [], "AMBER": [], "GREEN": []}

    for row in queue["queue"]:
        result = by_contract[row["contract"]]
        anns = ann_by_contract.get(row["contract"], [])
        clause_rows = "".join(
            f"<tr><td>{c['ordinal']}. {html.escape(c['heading'] or '')}</td>"
            f"<td>{_badge(c['rag'])}</td>"
            f"<td>{c['similarity']:.2f}</td>"
            f"<td class=\"reason\">{html.escape(c['reason'] or '')}</td></tr>"
            for c in result["clauses"]
        )
        findings = "".join(
            f"<tr><td></td><td>{_badge(f['rag'])}</td><td></td>"
            f"<td class=\"reason\">{html.escape(f['detail'])}</td></tr>"
            for f in result["findings"]
        )

        precedents = "".join(
            f'<div class="precedent"><b>Nearest precedent, clause {c["ordinal"]}</b>'
            f'{html.escape(c["suggested_response"])}</div>'
            for c in result["clauses"]
            if c["suggested_response"]
        )

        def _annotation_div(a: dict) -> str:
            if a["kind"] == "draft":
                css_class = "model-draft"
                label = f"Draft reply (model-generated), clause {a['ordinal']}"
            elif a["kind"] == "escalation":
                css_class = "model-check"
                label = f"Model check, clause {a['ordinal']}: raised to {a['escalated_to']}"
            else:
                css_class = "model-error"
                label = f"Model check note, clause {a['ordinal']}"
            return (
                f'<div class="model-note {css_class}"><b>{html.escape(label)}</b>'
                f'{html.escape(a["body"])}</div>'
            )

        model_notes = "".join(_annotation_div(a) for a in anns)

        second_opinion = effective_rag(row)
        if second_opinion != row["overall"]:
            verdict_html = (
                f'<span class="verdict-label">Initial result</span> {_badge(row["overall"])} '
                f'<span class="verdict-label">Review priority</span> {_badge(second_opinion)}'
            )
        else:
            verdict_html = _badge(row["overall"])

        lead_reason = (
            f'<div class="why"><b>Why it is here</b>{html.escape(row["reasons"][0])}</div>'
            if row["reasons"]
            else ""
        )

        card = (
            '<article class="contract"><div class="contract-head">'
            '<div class="contract-title">'
            f'<span class="pos">#{row["position"]}</span><div>'
            f'<h2>{html.escape(row["counterparty"] or "Unknown counterparty")}</h2>'
            f'<span class="filename">{html.escape(row["contract"])}</span></div></div>'
            f'<div class="verdicts">{verdict_html}</div></div>'
            f'{lead_reason}{precedents}{model_notes}'
            '<details class="clauses"><summary>View clause-by-clause check '
            f'({_plural(len(result["clauses"]), "clause")}, '
            f'{_plural(len(result["findings"]), "finding")})</summary>'
            '<table><tr><th>Clause</th><th>Result</th><th>Match</th><th>Why</th></tr>'
            f'{clause_rows}{findings}</table></details></article>'
        )
        cards_by_rag[effective_rag(row)].append(card)

    bucket_copy = {
        "RED": ("Needs review", "New, outside agreed limits, unreadable, or raised by a model check."),
        "AMBER": ("Known changes", "Matched to a previous decision and ready for a lawyer to confirm."),
        "GREEN": ("No issues found", "Matches the house template. Fast-tracking remains a legal policy choice."),
    }
    buckets = []
    for rag in ("RED", "AMBER", "GREEN"):
        title, description = bucket_copy[rag]
        cards = cards_by_rag[rag]
        buckets.append(
            f'<details class="bucket bucket-{rag.lower()}">'
            '<summary><span class="bucket-mark"></span><span>'
            f'<span class="bucket-title">{title}</span>'
            f'<span class="bucket-desc">{description}</span></span>'
            f'<span class="bucket-count">{_plural(len(cards), "contract")}</span></summary>'
            f'<div class="bucket-body">{"".join(cards)}</div></details>'
        )

    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>Contract Triage Queue</title><style>{_CSS}</style></head><body>'
        '<header class="masthead"><p class="eyebrow">Legal work queue</p>'
        '<h1>Contract triage</h1><p class="sub">Open a bucket, read the reason, then inspect '
        'the clauses that need attention. Model-generated text is labelled and remains a draft.'
        '</p></header><main><div class="legend"><span><b>RED</b> read properly</span>'
        '<span><b>AMBER</b> confirm a known change</span><span><b>GREEN</b> sample under policy</span>'
        '</div>' + "".join(buckets) + '</main></body></html>'
    )
