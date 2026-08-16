"""Clause segmentation: body text -> ordered Clauses + ordinal anomalies.

A clause marker is a line starting "N. " (digits, period, whitespace). "1.1"
sub-numbering and mid-line numbers ("limited to 100,000. More text") are not
markers. Ordinal irregularities (gap, regression, duplicate, missing start)
are recorded as anomalies - the clauses are still returned so the lawyer sees
the document, but the anomaly disqualifies GREEN downstream.
"""
from __future__ import annotations

import re

from .canonical import Anomaly, Clause, ParseError

_CLAUSE_MARKER_RE = re.compile(r"^(\d+)\.\s+", re.MULTILINE)


def split_heading(raw: str) -> tuple[str | None, str]:
    """Split "Heading. Body text" at the first period. No period -> no heading."""
    if not isinstance(raw, str):
        raise TypeError(f"split_heading expects str, got {type(raw).__name__}")
    idx = raw.find(".")
    if idx == -1:
        return None, raw.strip()
    return raw[:idx].strip(), raw[idx + 1 :].strip()


def segment(body: str) -> tuple[tuple[Clause, ...], tuple[Anomaly, ...]]:
    if not isinstance(body, str):
        raise TypeError(f"segment expects str, got {type(body).__name__}")
    markers = list(_CLAUSE_MARKER_RE.finditer(body))
    if not markers:
        raise ParseError("no numbered clauses found in document body")

    clauses: list[Clause] = []
    anomalies: list[Anomaly] = []
    for i, marker in enumerate(markers):
        start = marker.end()
        end = markers[i + 1].start() if i + 1 < len(markers) else len(body)
        ordinal = int(marker.group(1))
        heading, text = split_heading(body[start:end].strip())
        if heading is None:
            anomalies.append(
                Anomaly("missing_heading", f"clause {ordinal} has no heading sentence")
            )
        if not text:
            anomalies.append(Anomaly("empty_clause", f"clause {ordinal} has no body text"))
        clauses.append(Clause(ordinal=ordinal, heading=heading, text=text))

    anomalies.extend(_ordinal_anomalies(tuple(c.ordinal for c in clauses)))
    return tuple(clauses), tuple(anomalies)


def _ordinal_anomalies(ordinals: tuple[int, ...]) -> list[Anomaly]:
    anomalies: list[Anomaly] = []
    if ordinals[0] != 1:
        anomalies.append(
            Anomaly("ordinal_gap", f"clauses start at {ordinals[0]}, expected 1")
        )
    for prev, curr in zip(ordinals, ordinals[1:]):
        if curr == prev:
            anomalies.append(Anomaly("duplicate_ordinal", f"clause {curr} appears twice"))
        elif curr < prev:
            anomalies.append(
                Anomaly("ordinal_regression", f"clause {curr} follows clause {prev}")
            )
        elif curr > prev + 1:
            anomalies.append(
                Anomaly("ordinal_gap", f"clause {curr} follows clause {prev}")
            )
    return anomalies
