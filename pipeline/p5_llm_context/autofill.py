"""Draft replies for AMBER clauses from their matched precedent.

Display-only by construction: the draft goes into an annotation the report
renders for the lawyer to accept, edit or discard. Nothing here can touch a
verdict or send anything.
"""
from __future__ import annotations

from .client import OllamaClient

_PROMPT = """You are drafting a short reply to a counterparty's requested contract change,
on behalf of an in-house legal team. Write 2-3 professional sentences responding to THEIR
specific proposal below, accepting or countering it strictly per the precedent position.
Respond to the counterparty's OWN figures and wording. The precedent may mention different
figures (a previously agreed ceiling or floor): use it only to decide accept/counter —
never substitute the precedent's figure for the counterparty's. If their proposal falls
within what the precedent accepts, accept THEIR figure.

CLAUSE: {heading}
THE COUNTERPARTY'S PROPOSED CLAUSE: {proposed}
PRECEDENT (our previously agreed position): {precedent}

Reply with only the draft text, no preamble."""


def draft_reply(
    client: OllamaClient, heading: str, proposed_text: str, precedent_response: str, ordinal: int
) -> dict:
    if not precedent_response:
        raise ValueError("draft_reply requires a precedent suggested_response")
    text = client.chat(
        _PROMPT.format(heading=heading, proposed=proposed_text, precedent=precedent_response)
    ).strip()
    return {"ordinal": ordinal, "kind": "draft", "escalated_to": None, "body": text}
