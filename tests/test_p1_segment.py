"""segment() decides what counts as a clause. A wrong split either merges two
clauses (a deviation can hide in the merged text) or invents one. Ordinal
anomalies are the first GREEN precondition: they must be *recorded* while the
clauses are still returned (the lawyer needs the document either way)."""
import pytest

from pipeline.p1_parsing import Clause, ParseError, segment, split_heading

TWO_CLAUSES = "1. Purpose. Body one.\n\n2. Term. Body two."


class TestSplitHeading:
    def test_splits_at_first_period_exactly(self):
        assert split_heading("Purpose. The Parties wish.") == ("Purpose", "The Parties wish.")

    def test_heading_may_contain_semicolons(self):
        heading, text = split_heading("No Licence; No Obligation. Nothing is granted.")
        assert heading == "No Licence; No Obligation"
        assert text == "Nothing is granted."

    def test_no_period_means_no_heading_and_full_text_kept(self):
        assert split_heading("just words no period") == (None, "just words no period")

    def test_non_string_raises_type_error(self):
        with pytest.raises(TypeError, match="expects str"):
            split_heading(7)


class TestSegmentation:
    def test_two_clause_document_produces_exact_clauses(self):
        clauses, anomalies = segment(TWO_CLAUSES)
        assert clauses == (
            Clause(ordinal=1, heading="Purpose", text="Body one."),
            Clause(ordinal=2, heading="Term", text="Body two."),
        )
        assert anomalies == ()

    def test_multiline_body_is_kept_verbatim(self):
        clauses, _ = segment("1. Purpose. Line one\ncontinued line.")
        assert clauses[0].text == "Line one\ncontinued line."

    def test_midline_number_period_does_not_split_a_clause(self):
        body = "1. Liability. Limited to 100,000. More of clause one.\n2. Term. Two years."
        clauses, _ = segment(body)
        assert len(clauses) == 2
        assert clauses[0].text == "Limited to 100,000. More of clause one."

    def test_decimal_subnumbering_does_not_start_a_clause(self):
        clauses, _ = segment("1. Purpose. Body.\n1.1 Sub-point stays inside clause one.")
        assert len(clauses) == 1
        assert "1.1 Sub-point stays inside clause one." in clauses[0].text

    def test_no_markers_raises_parse_error(self):
        with pytest.raises(ParseError, match="no numbered clauses"):
            segment("A document with prose but no numbering at all.")


class TestOrdinalAnomalies:
    def test_clean_sequence_has_no_anomalies(self):
        _, anomalies = segment("1. A. x.\n2. B. y.\n3. C. z.")
        assert anomalies == ()

    def test_gap_is_recorded_and_clauses_still_returned(self):
        clauses, anomalies = segment("1. A. x.\n3. B. y.")
        assert [a.code for a in anomalies] == ["ordinal_gap"]
        assert "clause 3 follows clause 1" in anomalies[0].detail
        assert len(clauses) == 2

    def test_not_starting_at_one_is_a_gap(self):
        _, anomalies = segment("2. A. x.\n3. B. y.")
        assert [a.code for a in anomalies] == ["ordinal_gap"]
        assert "start at 2" in anomalies[0].detail

    def test_regression_is_recorded(self):
        _, anomalies = segment("1. A. x.\n2. B. y.\n1. C. z.")
        assert "ordinal_regression" in [a.code for a in anomalies]

    def test_duplicate_is_recorded(self):
        _, anomalies = segment("1. A. x.\n1. B. y.")
        assert [a.code for a in anomalies] == ["duplicate_ordinal"]

    def test_empty_clause_body_is_recorded(self):
        _, anomalies = segment("1. Purpose.\n2. Term. Two years.")
        assert [a.code for a in anomalies] == ["empty_clause"]
        assert "clause 1" in anomalies[0].detail
