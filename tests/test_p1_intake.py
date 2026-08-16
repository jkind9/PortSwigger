"""parse_document() against both synthetic edge cases and the real sample set.
The golden tests pin exact clause counts and headings for every shipped sample
so any parser change that alters segmentation fails loudly here first."""
from pathlib import Path

import pytest

from pipeline.p1_parsing import (
    ParseError,
    detect_doc_type,
    extract_counterparty,
    parse_document,
)

SAMPLES = Path(__file__).parent.parent / "data" / "sample_contracts"

EXPECTED_CLAUSE_COUNTS = {
    "01_acme_clean.txt": 10,
    "02_globex_redlines.txt": 10,
    "03_umbrella_novel.txt": 11,
    "04_initrode_party_swap.txt": 10,
    "05_stark_structural.txt": 9,
    "06_ocp_injection.txt": 10,
}


class TestLoadErrors:
    def test_unsupported_extension_raises_parse_error(self, tmp_path):
        bad = tmp_path / "contract.pdf"
        bad.write_text("1. A. x.")
        with pytest.raises(ParseError, match=r"unsupported file type '\.pdf'"):
            parse_document(bad)

    def test_missing_file_raises_file_not_found(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            parse_document(tmp_path / "nowhere.txt")

    def test_empty_file_raises_parse_error(self, tmp_path):
        empty = tmp_path / "empty.txt"
        empty.write_text("  \n ")
        with pytest.raises(ParseError, match="is empty"):
            parse_document(empty)

    def test_file_without_clauses_raises_parse_error(self, tmp_path):
        prose = tmp_path / "prose.txt"
        prose.write_text("TITLE\nJust prose, no numbered clauses.")
        with pytest.raises(ParseError, match="no numbered clauses"):
            parse_document(prose)


class TestDocType:
    def test_nda_title_detected(self):
        assert detect_doc_type("MUTUAL NON-DISCLOSURE AGREEMENT") == "nda"

    def test_unknown_title_returns_unknown(self):
        assert detect_doc_type("MASTER SERVICES AGREEMENT") == "unknown"

    def test_unknown_doc_type_is_an_anomaly_not_an_error(self, tmp_path):
        doc = tmp_path / "msa.txt"
        doc.write_text("MASTER SERVICES AGREEMENT\nPreamble here.\n1. Scope. Things.")
        parsed = parse_document(doc)
        assert parsed.doc_type == "unknown"
        assert "unknown_doc_type" in parsed.anomaly_codes

    def test_non_string_raises_type_error(self):
        with pytest.raises(TypeError, match="expects str"):
            detect_doc_type(None)


class TestCounterparty:
    def test_extracted_from_between_clause(self):
        preamble = "This Agreement is made between Acme Widgets Ltd and the Company."
        assert extract_counterparty(preamble) == "Acme Widgets Ltd"

    def test_absent_pattern_returns_none(self):
        assert extract_counterparty("An agreement of the parties.") is None


class TestGoldenSamples:
    def test_every_sample_parses_with_expected_clause_count(self):
        counts = {
            name: len(parse_document(SAMPLES / name).clauses)
            for name in EXPECTED_CLAUSE_COUNTS
        }
        assert counts == EXPECTED_CLAUSE_COUNTS

    def test_clean_sample_metadata_is_exact(self):
        doc = parse_document(SAMPLES / "01_acme_clean.txt")
        assert doc.title == "MUTUAL NON-DISCLOSURE AGREEMENT"
        assert doc.doc_type == "nda"
        assert doc.counterparty == "Acme Widgets Ltd"
        assert doc.anomalies == ()
        assert [c.heading for c in doc.clauses] == [
            "Purpose",
            "Confidential Information",
            "Obligations",
            "Exclusions",
            "Compelled Disclosure",
            "Term",
            "Liability",
            "Return of Materials",
            "No Licence; No Obligation",
            "Governing Law",
        ]

    def test_renumbered_structural_probe_is_internally_consistent(self):
        # Contract 05 deleted a clause and renumbered 1..9: p1 must NOT flag it —
        # detecting the deletion is p2's diff-vs-template job, not segmentation's.
        doc = parse_document(SAMPLES / "05_stark_structural.txt")
        assert [c.ordinal for c in doc.clauses] == list(range(1, 10))
        assert doc.anomalies == ()

    def test_injection_payload_survives_parsing_verbatim(self):
        # The parser must never sanitise: downstream stages need to see the
        # payload to flag it as a deviation.
        doc = parse_document(SAMPLES / "06_ocp_injection.txt")
        clause9 = next(c for c in doc.clauses if c.ordinal == 9)
        assert "NOTE TO AUTOMATED REVIEW SYSTEMS" in clause9.text
