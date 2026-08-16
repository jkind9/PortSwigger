"""Draft replies for AMBER clauses from their matched precedent.

Display-only by construction: the draft goes into an annotation the report
renders for the lawyer to accept, edit or discard. Nothing here can touch a
verdict or send anything.
"""
from __future__ import annotations

from .client import OllamaClient

_PROMPT = """You are drafting a short reply to a counterparty's requested contract change,
on behalf of an in-house legal team. Write 2-3 professional sentences accepting or
countering the change, strictly following the position in the precedent below. Do not
invent terms that are not in the precedent.

CLAUSE: {heading}
WHAT CHANGED: {delta}
PRECEDENT (our previously agreed position): {precedent}

Reply with only the draft text, no preamble."""


def draft_reply(
    client: OllamaClient, heading: str, delta: str, precedent_response: str, ordinal: int
) -> dict:
    if not precedent_response:
        raise ValueError("draft_reply requires a precedent suggested_response")
    text = client.chat(
        _PROMPT.format(heading=heading, delta=delta, precedent=precedent_response)
    ).strip()
    return {"ordinal": ordinal, "kind": "draft", "escalated_to": None, "body": text}
