"""queue_report.html: the artifact a lawyer opens Monday morning.

Self-contained (inline CSS, no external requests). Initial results are the
deterministic system's; p5 annotations render as a visually distinct
"additional model check" that can only ever ADD caution.
"""
from __future__ import annotations

import html

_RAG_COLOURS = {"GREEN": "#1a7f37", "AMBER": "#b58900", "RED": "#c0392b"}

_CSS = """
body { font-family: -apple-system, 'Segoe UI', sans-serif; margin: 2rem auto; max-width: 60rem;
       color: #1c2733; background: #f7f8fa; }
h1 { font-size: 1.5rem; } .sub { color: #5a6b7b; margin-bottom: 1.5rem; }
.card { background: #fff; border: 1px solid #dde3ea; border-radius: 8px; margin: .8rem 0; padding: .9rem 1.1rem; }
.badge { display: inline-block; padding: .15rem .55rem; border-radius: 99px; color: #fff;
         font-weight: 600; font-size: .8rem; }
.pos { color: #5a6b7b; font-variant-numeric: tabular-nums; margin-right: .6rem; }
details { margin-top: .6rem; } summary { cursor: pointer; color: #33566b; }
table { border-collapse: collapse; width: 100%; margin-top: .6rem; font-size: .85rem; }
th, td { text-align: left; padding: .35rem .5rem; border-bottom: 1px solid #eef1f5; vertical-align: top; }
.reason { color: #5a6b7b; } .second { background: #f3ecff; border-left: 3px solid #7c4dff;
          padding: .4rem .6rem; margin-top: .4rem; font-size: .85rem; }
.second b { color: #5527be; }
"""


def _badge(rag: str) -> str:
    return f'<span class="badge" style="background:{_RAG_COLOURS[rag]}">{rag}</span>'


def render_report(queue: dict, results: list[dict], annotations: dict | None = None) -> str:
    by_contract = {r["contract"]: r for r in results}
    ann_by_contract = annotations or {}

    cards = []
    for row in queue["queue"]:
        result = by_contract[row["contract"]]
        anns = ann_by_contract.get(row["contract"], [])
        clause_rows = "".join(
            f"<tr><td>{c['ordinal']}. {html.escape(c['heading'] or '')}</td>"
            f"<td>{_badge(c['rag'])}</td>"
            f"<td>{c['similarity']:.2f}</td>"
            f"<td class='reason'>{html.escape(c['reason'] or '')}"
            + (
                f"<br><i>{html.escape(c['suggested_response'])}</i>"
                if c["suggested_response"]
                else ""
            )
            + "</td></tr>"
            for c in result["clauses"]
        )
        findings = "".join(
            f"<tr><td></td><td>{_badge(f['rag'])}</td><td></td>"
            f"<td class='reason'>{html.escape(f['detail'])}</td></tr>"
            for f in result["findings"]
        )
        def _annotation_div(a: dict) -> str:
            if a["kind"] == "draft":
                label = f"Suggested reply, clause {a['ordinal']}"
            elif a["kind"] == "escalation":
                label = (
                    f"Additional model check, clause {a['ordinal']}: "
                    f"raised to {html.escape(a['escalated_to'])}"
                )
            else:
                label = f"Model check note, clause {a['ordinal']}"
            return f"<div class='second'><b>{label}:</b> {html.escape(a['body'])}</div>"

        second = "".join(_annotation_div(a) for a in anns)

        second_opinion = row.get("second_opinion")
        if second_opinion:
            verdict_html = (
                f"Initial result: {_badge(row['overall'])} · "
                f"Review priority: {_badge(second_opinion)}"
            )
        else:
            verdict_html = _badge(row["overall"])

        lead_reason = (
            f"<div class='reason' style='margin-top:.3rem'>{html.escape(row['reasons'][0])}</div>"
            if row["reasons"]
            else ""
        )

        def _plural(n: int, word: str) -> str:
            return f"{n} {word}{'' if n == 1 else 's'}"

        cards.append(
            f"<div class='card'><span class='pos'>#{row['position']}</span>"
            f"{verdict_html} <b>{html.escape(row['contract'])}</b>"
            f" · {html.escape(row['counterparty'] or 'unknown counterparty')}"
            f"{lead_reason}{second}"
            f"<details><summary>{_plural(len(result['clauses']), 'clause')}, "
            f"{_plural(len(result['findings']), 'finding')}</summary>"
            f"<table><tr><th>Clause</th><th>Verdict</th><th>Similarity</th><th>Why / suggested response</th></tr>"
            f"{clause_rows}{findings}</table></details></div>"
        )

    return (
        "<meta charset='utf-8'><title>Contract Triage Queue</title>"
        f"<style>{_CSS}</style><h1>Contract triage queue</h1>"
        "<p class='sub'>Read top to bottom. RED needs a proper read; AMBER arrives with its "
        "precedent; GREEN is fast-track eligible (sample per policy). Purple boxes are "
        "additional checks from a local language model. They can raise a contract's review "
        "priority, never lower it.</p>" + "".join(cards)
    )
