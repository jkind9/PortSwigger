"""Draft replies for AMBER clauses from their matched precedent.

Display-only: the draft goes into an annotation the report renders for the
lawyer to accept, edit or discard. Nothing here can touch a verdict or send
anything. Draft wording is sanitised before display: it is written to be sent
to a counterparty, so it must not reveal precedent IDs, other customers'
names, or internal negotiation dates (the lawyer still sees the precedent in
the report row itself).
"""
from __future__ import annotations

import re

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

# Sentence boundary: end punctuation, optionally followed by a closing quote,
# then whitespace. Two fixed-width lookbehinds because re requires them.
_SENTENCE_BOUNDARY_RE = re.compile(
    "(?:(?<=[.!?])|(?<=[.!?][\"'”’]))\\s+"
)
_PRECEDENT_ID_RE = re.compile(r"\bP\d+\b")
_ISO_DATE_RE = re.compile(r"\b\d{4}[-‑]\d{2}[-‑]\d{2}\b")
_FALLBACK_DRAFT = "We accept the proposed clause as written."


def sanitise_draft(text: str, internal_names: tuple[str, ...] = ()) -> str:
    """Drop any sentence that reveals internal negotiation history: a
    precedent ID (P1, P4, ...), the word "precedent", an internal date, or
    another customer's name. If nothing survives, fall back to a generic
    acceptance rather than an empty draft."""
    kept = []
    for sentence in _SENTENCE_BOUNDARY_RE.split(text):
        lowered = sentence.lower()
        if _PRECEDENT_ID_RE.search(sentence) or _ISO_DATE_RE.search(sentence):
            continue
        if "precedent" in lowered:
            continue
        if any(name.lower() in lowered for name in internal_names):
            continue
        kept.append(sentence.strip())
    return " ".join(s for s in kept if s).strip() or _FALLBACK_DRAFT


def draft_reply(
    client: OllamaClient,
    heading: str,
    proposed_text: str,
    precedent_response: str,
    ordinal: int,
    basis: str = "",
    internal_names: tuple[str, ...] = (),
) -> dict:
    """Wording for an AMBER acceptance. Only bounds-passed deviations are
    drafted (rag == AMBER implies the rules accepted the ask), so the decision
    handed to the model is always 'accept'; the model has no discretion.
    internal_names are precedent counterparties that must never appear in
    outbound wording."""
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
    return {
        "ordinal": ordinal,
        "kind": "draft",
        "escalated_to": None,
        "body": sanitise_draft(text, internal_names),
    }
