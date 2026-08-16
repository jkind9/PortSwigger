"""File intake: path -> ParsedDocument.

Supports .txt and .docx (via python-docx, imported only when needed and loud
when absent). Unknown extensions and empty files raise ParseError; an
unrecognised document type is an anomaly, not an error — the document still
parses, but it can never be GREEN.
"""
from __future__ import annotations

import re
from pathlib import Path

from .canonical import Anomaly, ParsedDocument, ParseError
from .segment import _CLAUSE_MARKER_RE, segment

_COUNTERPARTY_RE = re.compile(r"\bbetween\s+(.+?)\s+and\b")

_DOC_TYPE_MARKERS = {
    "nda": "NON-DISCLOSURE",
}


def load_text(path: Path) -> str:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return path.read_text(encoding="utf-8")
    if suffix == ".docx":
        try:
            import docx  # type: ignore[import-untyped]
        except ImportError as exc:
            raise ImportError(
                "python-docx is required for .docx intake. "
                "Install it with: pip install python-docx"
            ) from exc
        return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)
    raise ParseError(f"unsupported file type {suffix!r} for {path.name} (expected .txt or .docx)")


def detect_doc_type(title: str) -> str:
    if not isinstance(title, str):
        raise TypeError(f"detect_doc_type expects str, got {type(title).__name__}")
    upper = title.upper()
    for doc_type, marker in _DOC_TYPE_MARKERS.items():
        if marker in upper:
            return doc_type
    return "unknown"


def extract_counterparty(preamble: str) -> str | None:
    match = _COUNTERPARTY_RE.search(preamble)
    return match.group(1) if match else None


def parse_document(path: Path) -> ParsedDocument:
    path = Path(path)
    full_text = load_text(path)
    if not full_text.strip():
        raise ParseError(f"{path.name} is empty")

    first_marker = _CLAUSE_MARKER_RE.search(full_text)
    if first_marker is None:
        raise ParseError(f"no numbered clauses found in {path.name}")

    head = full_text[: first_marker.start()]
    head_lines = [line.strip() for line in head.splitlines() if line.strip()]
    if not head_lines:
        raise ParseError(f"{path.name} has no title line before its first clause")
    title = head_lines[0]
    preamble = " ".join(head_lines[1:])

    clauses, anomalies = segment(full_text[first_marker.start() :])

    doc_type = detect_doc_type(title)
    if doc_type == "unknown":
        anomalies = anomalies + (
            Anomaly("unknown_doc_type", f"title {title!r} matches no known document type"),
        )

    return ParsedDocument(
        source_file=path.name,
        doc_type=doc_type,
        title=title,
        preamble=preamble,
        counterparty=extract_counterparty(preamble),
        clauses=clauses,
        anomalies=anomalies,
    )
