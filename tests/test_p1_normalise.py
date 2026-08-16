"""normalise() is the equality lens for the whole diff engine: if it maps two
different legal meanings to the same string, a deviation vanishes. Every test
pins one exact transformation or one thing it must NOT do."""
import pytest

from pipeline.p1_parsing import normalise


class TestCharacterSubstitutions:
    def test_smart_double_quotes_become_straight(self):
        assert normalise("“Confidential”") == '"Confidential"'

    def test_smart_single_quotes_become_straight(self):
        assert normalise("Party’s") == "Party's"

    def test_en_dash_becomes_hyphen(self):
        assert normalise("2024–2026") == "2024-2026"

    def test_em_dash_becomes_hyphen(self):
        assert normalise("cap — unlimited") == "cap - unlimited"

    def test_non_breaking_space_collapses_like_whitespace(self):
        assert normalise("GBP 100,000") == "GBP 100,000"


class TestWhitespace:
    def test_runs_of_mixed_whitespace_collapse_to_single_space(self):
        assert normalise("a  b\n\tc") == "a b c"

    def test_leading_and_trailing_whitespace_stripped(self):
        assert normalise("  three (3) years ") == "three (3) years"

    def test_whitespace_only_input_becomes_empty(self):
        assert normalise(" \n\t ") == ""


class TestWhatMustNotChange:
    def test_case_is_preserved_because_defined_terms_are_case_sensitive(self):
        assert normalise("Disclosing Party") == "Disclosing Party"
        assert normalise("disclosing party") == "disclosing party"

    def test_digits_and_amounts_pass_through_untouched(self):
        assert normalise("GBP 100,000") == "GBP 100,000"

    def test_negations_are_not_touched(self):
        assert normalise("shall not disclose") == "shall not disclose"


class TestContract:
    def test_idempotent(self):
        once = normalise("“a”  b’s—c")
        assert normalise(once) == once

    def test_non_string_raises_type_error(self):
        with pytest.raises(TypeError, match="expects str, got NoneType"):
            normalise(None)

    def test_bytes_raise_type_error(self):
        with pytest.raises(TypeError, match="expects str, got bytes"):
            normalise(b"text")
