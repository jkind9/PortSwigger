"""Canonical document schema - the contract between pipeline stages.

p1 produces a ParsedDocument; p2..p4 consume it. Anomalies are recorded, never
swallowed: any anomaly on a document disqualifies it from GREEN downstream
(fail closed). A ParseError means no usable document could be produced at all.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict


class ParseError(Exception):
    """Raised when a file cannot be turned into a ParsedDocument at all."""


@dataclass(frozen=True)
class Anomaly:
    """A recoverable parse irregularity that must surface downstream.

    code is machine-checkable (tests and the GREEN preconditions key on it);
    detail is for the human report.
    """

    code: str
    detail: str


@dataclass(frozen=True)
class Clause:
    ordinal: int
    heading: str | None
    text: str


@dataclass(frozen=True)
class ParsedDocument:
    source_file: str
    doc_type: str
    title: str
    preamble: str
    counterparty: str | None
    clauses: tuple[Clause, ...]
    anomalies: tuple[Anomaly, ...] = field(default=())

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def anomaly_codes(self) -> tuple[str, ...]:
        return tuple(a.code for a in self.anomalies)
