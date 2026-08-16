"""VectorIndex: family-filtered top-k retrieval over the precedent library.

Hybrid search in miniature: a hard metadata filter (template clause family)
runs BEFORE vector ranking, so a liability deviation only ever competes
against liability precedents — the mitigation for boilerplate-dominated
similarity (PLAN.md §3). Same shape as an OpenSearch hybrid query.
"""
from __future__ import annotations

from dataclasses import dataclass

from .tfidf import TfidfModel, cosine, fit


@dataclass(frozen=True)
class Retrieved:
    precedent_id: str
    similarity: float
    rank: int


class VectorIndex:
    def __init__(self, precedents: list[dict]):
        if not precedents:
            raise ValueError("cannot build an index over zero precedents")
        for p in precedents:
            for field in ("id", "template_clause", "original_ask", "agreed_outcome"):
                if field not in p:
                    raise KeyError(f"precedent missing required field {field!r}: {p.get('id', '?')}")
        self._precedents = {p["id"]: p for p in precedents}
        corpus = [self._searchable_text(p) for p in precedents]
        self._model: TfidfModel = fit(corpus)
        self._vectors = {
            p["id"]: self._model.vector(self._searchable_text(p)) for p in precedents
        }

    @staticmethod
    def _searchable_text(p: dict) -> str:
        return f"{p['original_ask']} {p['agreed_outcome']}"

    def precedent(self, precedent_id: str) -> dict:
        return self._precedents[precedent_id]

    def family(self, template_clause: int) -> list[dict]:
        return [
            p for p in self._precedents.values() if p["template_clause"] == template_clause
        ]

    def query(self, text: str, template_clause: int, k: int = 3) -> list[Retrieved]:
        """Top-k precedents for `text`, restricted to the clause family.
        An empty result means the family has no precedents at all — the
        caller must treat that as novelty, not as an error."""
        candidates = self.family(template_clause)
        query_vec = self._model.vector(text)
        scored = sorted(
            (
                (cosine(query_vec, self._vectors[p["id"]]), p["id"])
                for p in candidates
            ),
            key=lambda s: (-s[0], s[1]),
        )
        return [
            Retrieved(precedent_id=pid, similarity=round(sim, 4), rank=i + 1)
            for i, (sim, pid) in enumerate(scored[:k])
        ]
