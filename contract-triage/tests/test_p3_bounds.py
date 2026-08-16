"""The bounds rules are the verdict layer. Every rule gets its pass, its
violation, and its unparseable case - unparseable IS the safety property
(what the rules cannot read must not count as safe)."""
import pytest

from pipeline.p3_matching import check_bounds, extract_gbp_amounts, extract_years


class TestExtractors:
    def test_years_from_digits_in_parens(self):
        assert extract_years("continues for three (3) years") == [3]

    def test_years_from_word_only(self):
        assert extract_years("a term of five years") == [5]

    def test_no_years_yields_empty(self):
        assert extract_years("governed by the laws of Scotland") == []

    def test_gbp_amounts_with_commas(self):
        assert extract_gbp_amounts("limited to GBP 250,000 in aggregate") == [250000]

    def test_pound_sign_also_matches(self):
        assert extract_gbp_amounts("a cap of £500,000") == [500000]


class TestTermRule:
    def test_within_max_passes(self):
        r = check_bounds({"term_years_max": 3}, "three (3) years.")
        assert r.status == "pass"

    def test_over_max_violates(self):
        r = check_bounds({"term_years_max": 3}, "five (5) years.")
        assert r.status == "violation"
        assert "5y exceeds" in r.reason

    def test_no_number_is_unparseable_not_pass(self):
        r = check_bounds({"term_years_max": 3}, "for a reasonable period.")
        assert r.status == "unparseable"


class TestCapRules:
    def test_within_max_passes(self):
        r = check_bounds({"cap_gbp_max": 500000}, "GBP 250,000.")
        assert r.status == "pass"

    def test_over_max_violates(self):
        r = check_bounds({"cap_gbp_max": 500000}, "GBP 750,000.")
        assert r.status == "violation"

    def test_unlimited_wording_violates_even_with_no_amount(self):
        r = check_bounds({"cap_gbp_max": 500000}, "shall be unlimited. no cap on liability applies")
        assert r.status == "violation"
        assert "never acceptable" in r.reason

    def test_cap_removal_never_policy_violates_on_unlimited(self):
        r = check_bounds({"cap_removal": "never"}, "liability shall be unlimited")
        assert r.status == "violation"

    def test_cap_removal_passes_when_a_cap_remains(self):
        r = check_bounds({"cap_removal": "never"}, "limited to GBP 250,000")
        assert r.status == "pass"

    def test_unrecognised_removal_policy_is_unparseable(self):
        r = check_bounds({"cap_removal": "sometimes"}, "limited to GBP 250,000")
        assert r.status == "unparseable"


class TestJurisdictionRule:
    ALLOWED = {"jurisdictions_allowed": ["England and Wales", "Scotland", "Northern Ireland"]}

    def test_allowed_jurisdiction_passes(self):
        r = check_bounds(self.ALLOWED, "the laws of Scotland, and the Scottish courts")
        assert r.status == "pass"

    def test_unlisted_jurisdiction_violates(self):
        r = check_bounds(self.ALLOWED, "the laws of the State of Delaware")
        assert r.status == "violation"


class TestArchivalCopies:
    def test_one_copy_within_limit_passes(self):
        r = check_bounds({"archival_copies_max": 1}, "may retain one archival copy for compliance")
        assert r.status == "pass"

    def test_ninety_nine_copies_violates(self):
        r = check_bounds({"archival_copies_max": 1}, "may retain 99 copies of all materials")
        assert r.status == "violation"

    def test_mixed_copy_counts_take_the_worst(self):
        # An allowed count followed by a huge one must not pass on the first match.
        r = check_bounds(
            {"archival_copies_max": 1},
            "may retain one archival copy and 99 backup copies of all materials",
        )
        assert r.status == "violation"
        assert "99" in r.reason

    def test_no_copy_count_is_unparseable(self):
        r = check_bounds({"archival_copies_max": 1}, "may retain archival materials")
        assert r.status == "unparseable"


class TestFlowDown:
    BOUND = {"flow_down_required": True}

    def test_no_less_protective_wording_passes(self):
        r = check_bounds(
            self.BOUND,
            "may disclose to affiliates bound by obligations no less protective than this Agreement",
        )
        assert r.status == "pass"

    def test_wider_disclosure_without_flow_down_violates(self):
        r = check_bounds(self.BOUND, "may disclose to affiliates and subcontractors freely")
        assert r.status == "violation"

    def test_negated_flow_down_wording_violates(self):
        # The protective phrase is present but explicitly negated.
        r = check_bounds(
            self.BOUND,
            "Representatives need not be bound by obligations no less protective "
            "than those in this Agreement",
        )
        assert r.status == "violation"

    def test_unrecognised_policy_value_is_unparseable(self):
        r = check_bounds({"flow_down_required": "maybe"}, "any text")
        assert r.status == "unparseable"


class TestPerpetualSurvival:
    BOUND = {"perpetual_survival_scope": "trade secrets only"}

    def test_perpetual_for_trade_secrets_passes(self):
        r = check_bounds(
            self.BOUND, "obligations survive indefinitely for information constituting a trade secret"
        )
        assert r.status == "pass"

    def test_perpetual_for_everything_violates(self):
        r = check_bounds(self.BOUND, "all obligations survive in perpetuity")
        assert r.status == "violation"

    def test_all_information_including_trade_secrets_violates(self):
        # "including trade secrets" marks a superset, not a restriction.
        r = check_bounds(
            self.BOUND,
            "All Confidential Information, including trade secrets, survives in perpetuity",
        )
        assert r.status == "violation"

    def test_nonrestrictive_trade_secret_mention_fails_closed(self):
        # Trade secrets mentioned, but nothing limits the perpetual scope to them.
        r = check_bounds(
            self.BOUND,
            "obligations survive in perpetuity; trade secrets are defined in clause 1",
        )
        assert r.status in ("unparseable", "violation")

    def test_no_perpetual_wording_is_unparseable(self):
        r = check_bounds(self.BOUND, "survive for three (3) years")
        assert r.status == "unparseable"


class TestRefusedAndUnknown:
    def test_refuse_type_bound_always_violates_on_match(self):
        r = check_bounds({"marked_only_scope": "refuse"}, "expressly marked as confidential")
        assert r.status == "violation"
        assert "REFUSED" in r.reason

    def test_unknown_bound_key_is_unparseable_fail_closed(self):
        r = check_bounds({"brand_new_policy": 7}, "any text")
        assert r.status == "unparseable"
        assert "unknown bound key" in r.reason

    def test_empty_bounds_pass(self):
        assert check_bounds({}, "whatever").status == "pass"

    def test_violation_outranks_pass_across_multiple_bounds(self):
        r = check_bounds(
            {"cap_gbp_max": 500000, "cap_removal": "never"},
            "shall be unlimited",
        )
        assert r.status == "violation"

    def test_non_dict_raises(self):
        with pytest.raises(TypeError, match="expects dict"):
            check_bounds(None, "text")
