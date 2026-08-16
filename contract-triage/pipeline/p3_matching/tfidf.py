"""Stdlib TF-IDF vectors + cosine - the POC embedder behind VectorIndex.

Deliberately boring: with a hard clause-family filter in front of it, retrieval
ranks at most a handful of candidates, and lexical overlap is a sound signal
for "same negotiation ask". The interface is the point - a neural embedding
model (sentence-transformers locally, OpenSearch k-NN in production) is a
drop-in replacement.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

_TOKEN_RE = re.compile(r"[a-z0-9£][a-z0-9,£]*")


def tokenize(text: str) -> list[str]:
    if not isinstance(text, str):
        raise TypeError(f"tokenize expects str, got {type(text).__name__}")
    return _TOKEN_RE.findall(text.lower())


@dataclass(frozen=True)
class TfidfModel:
    idf: dict[str, float]

    def vector(self, text: str) -> dict[str, float]:
        tokens = tokenize(text)
        if not tokens:
            return {}
        counts: dict[str, int] = {}
        for t in tokens:
            counts[t] = counts.get(t, 0) + 1
        default_idf = max(self.idf.values(), default=1.0)  # unseen tokens are maximally informative
        return {
            t: (c / len(tokens)) * self.idf.get(t, default_idf)
            for t, c in counts.items()
        }


def fit(corpus: list[str]) -> TfidfModel:
    """IDF over the given documents. Raises on an empty corpus: an index over
    nothing is a configuration error, not a valid state."""
    if not corpus:
        raise ValueError("cannot fit a TF-IDF model on an empty corpus")
    doc_freq: dict[str, int] = {}
    for doc in corpus:
        for token in set(tokenize(doc)):
            doc_freq[token] = doc_freq.get(token, 0) + 1
    n = len(corpus)
    return TfidfModel(
        idf={t: math.log((1 + n) / (1 + df)) + 1.0 for t, df in doc_freq.items()}
    )


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(w * b.get(t, 0.0) for t, w in a.items())
    norm = math.sqrt(sum(w * w for w in a.values())) * math.sqrt(
        sum(w * w for w in b.values())
    )
    return dot / norm if norm else 0.0
