"""Draft replies for AMBER clauses from their matched precedent.

Display-only by construction: the draft goes into an annotation the report
renders for the lawyer to accept, edit or discard. Nothing here can touch a
verdict or send anything.
"""
from __future__ import annotations

from .client import OllamaClient

_PROMPT = """You are wording a short reply to a counterparty's requested contract change, on
behalf of an in-house legal team. The DECISION IS ALREADY MADE by the team's policy rules —
you are only drafting the wording for it. Do not change the decision, do not introduce
figures other than the counterparty's own.

CLAUSE: {heading}
THE COUNTERPARTY'S PROPOSED CLAUSE: {proposed}
POLICY DECISION (already made): ACCEPT the counterparty's proposal as written. Basis: {basis}
SUPPORTING PRECEDENT: {precedent}

Write 2-3 professional sentences accepting their proposal, referring to their own
figures/wording. Reply with only the draft text, no preamble."""


def draft_reply(
    client: OllamaClient,
    heading: str,
    proposed_text: str,
    precedent_response: str,
    ordinal: int,
    basis: str = "",
) -> dict:
    """Wording for an AMBER acceptance. Only bounds-passed deviations are
    drafted (rag == AMBER implies the rules accepted the ask), so the decision
    handed to the model is always 'accept' — the model has no discretion."""
    if not precedent_response:
        raise ValueError("draft_reply requires a precedent suggested_response")
    text = client.chat(
        _PROMPT.format(
            heading=heading,
            proposed=proposed_text,
            basis=basis or "within previously accepted limits",
            precedent=precedent_response,
        )
    ).strip()
    return {"ordinal": ordinal, "kind": "draft", "escalated_to": None, "body": text}
