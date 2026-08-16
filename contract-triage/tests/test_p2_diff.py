"""classify() draws the cosmetic/material line. The tripwire tests are the
point: two edits with near-identical character similarity must land on
opposite sides because of WHAT changed, not how much."""
import pytest

from pipeline.p2_deviation import changed_tokens, classify, trips_wire

TEMPLATE_RETURN = (
    "On written request of the Disclosing Party, the Receiving Party shall promptly "
    "return or destroy all Confidential Information and certify in writing that it has done so."
)
TEMPLATE_TERM = (
    "This Agreement commences on the date of last signature and continues for two (2) years. "
    "The obligations of confidentiality survive for three (3) years from the date of each disclosure."
)


class TestTripsWire:
    def test_digit_tokens_trip(self):
        assert trips_wire("(2)") is True
        assert trips_wire("100,000") is True

    def test_number_words_trip(self):
        assert trips_wire("three") is True
        assert trips_wire("thousand") is True

    def test_negations_and_modals_trip(self):
        for word in ("not", "no", "never", "without", "shall", "may"):
            assert trips_wire(word) is True, word

    def test_ordinary_words_do_not_trip(self):
        for word in ("Upon", "that", "lawful,", "promptly"):
            assert trips_wire(word) is False, word

    def test_punctuation_and_case_are_ignored_when_checking(self):
        assert trips_wire("Never,") is True
        assert trips_wire("(three)") is True

    def test_non_string_raises(self):
        with pytest.raises(TypeError, match="expects str"):
            trips_wire(3)


class TestChangedTokens:
    def test_single_word_substitution(self):
        removed, added = changed_tokens("On written request", "Upon written request")
        assert removed == ("On",)
        assert added == ("Upon",)

    def test_identical_after_normalisation_yields_nothing(self):
        removed, added = changed_tokens("a  b", "a b")
        assert removed == ()
        assert added == ()


class TestClassify:
    def test_exact_after_normalisation_is_match(self):
        diff = classify("two (2) years", "two  (2) years")
        assert diff.status == "match"
        assert diff.similarity == 1.0
        assert diff.delta is None

    def test_upon_for_on_is_cosmetic(self):
        contract = TEMPLATE_RETURN.replace("On written", "Upon written")
        diff = classify(TEMPLATE_RETURN, contract)
        assert diff.status == "cosmetic"
        assert diff.similarity >= 0.95

    def test_term_change_is_deviation_despite_high_similarity(self):
        # ~6 characters change out of ~190: similarity is comparable to the
        # cosmetic case above, but the digit tripwire must force a deviation.
        contract = TEMPLATE_TERM.replace("two (2) years.", "three (3) years.", 1)
        diff = classify(TEMPLATE_TERM, contract)
        assert diff.status == "deviation"
        assert diff.similarity >= 0.95  # proves the threshold alone would have greened it
        assert "three" in diff.delta

    def test_inserted_negation_is_deviation(self):
        contract = TEMPLATE_RETURN.replace("shall promptly return", "shall not promptly return")
        diff = classify(TEMPLATE_RETURN, contract)
        assert diff.status == "deviation"

    def test_single_word_party_swap_is_the_documented_blind_spot(self):
        # A single "Receiving"->"Disclosing" swap in a long clause trips
        # nothing and stays above the cosmetic floor. This test PINS the miss:
        # if the deterministic layer ever starts catching it, the p5 judge
        # probe and the eval story must be rewritten. (A two-word swap in a
        # short clause IS caught - see the ground-truth probe note.)
        template_obligations = (
            "The Receiving Party shall: (a) use Confidential Information solely for the "
            "Purpose; (b) not disclose it to any third party except to employees, officers "
            "and professional advisers who need to know it for the Purpose and are bound by "
            "obligations no less protective than this Agreement; and (c) protect it with at "
            "least the degree of care it uses for its own confidential information, and no "
            "less than reasonable care."
        )
        swapped = template_obligations.replace(
            "The Receiving Party shall", "The Disclosing Party shall"
        )
        diff = classify(template_obligations, swapped)
        assert diff.status == "cosmetic"
        assert diff.similarity >= 0.95

    def test_large_rewrite_is_deviation_by_similarity_alone(self):
        diff = classify(TEMPLATE_TERM, "Liability is unlimited for everything, forever.")
        assert diff.status == "deviation"
        assert diff.similarity < 0.5
