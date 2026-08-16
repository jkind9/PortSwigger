"""Retrieval + verdicts over the real precedent library and real contracts.
The trap tests are the reason p3 exists: high similarity must never outrank
an absolute prohibition."""
import json
from pathlib import Path

import pytest

from pipeline.p1_parsing import parse_document
from pipeline.p2_deviation import build_deviation_artifact
from pipeline.p3_matching import VectorIndex, fit, match_deviations, tokenize

DATA = Path(__file__).parent.parent / "data"
PRECEDENTS = json.loads((DATA / "precedents.json").read_text(encoding="utf-8"))
TEMPLATE = parse_document(DATA / "templates" / "nda_house_template.txt")


def _matches(name):
    contract = parse_document(DATA / "sample_contracts" / name)
    artifact = build_deviation_artifact(contract, TEMPLATE)
    return match_deviations(artifact, VectorIndex(PRECEDENTS))


def _row(matches, ordinal):
    return next(r for r in matches["deviations"] if r["ordinal"] == ordinal)


class TestIndexConstruction:
    def test_empty_precedent_list_raises(self):
        with pytest.raises(ValueError, match="zero precedents"):
            VectorIndex([])

    def test_missing_required_field_raises(self):
        with pytest.raises(KeyError, match="original_ask"):
            VectorIndex([{"id": "X", "template_clause": 1, "agreed_outcome": "y"}])

    def test_empty_corpus_fit_raises(self):
        with pytest.raises(ValueError, match="empty corpus"):
            fit([])

    def test_tokenize_rejects_non_string(self):
        with pytest.raises(TypeError, match="expects str"):
            tokenize(42)


class TestFamilyFilter:
    def test_query_never_leaves_the_clause_family(self):
        index = VectorIndex(PRECEDENTS)
        liability_family = {p["id"] for p in PRECEDENTS if p["template_clause"] == 7}
        hits = index.query("liability cap GBP 250,000", template_clause=7)
        assert {h.precedent_id for h in hits} <= liability_family
        assert hits  # P3 and P8 exist

    def test_family_with_no_precedents_returns_empty(self):
        index = VectorIndex(PRECEDENTS)
        assert index.query("anything at all", template_clause=9) == []


class TestGlobexKnownDeviations:
    def test_all_three_deviations_land_amber_with_citations(self):
        matches = _matches("02_globex_redlines.txt")
        by_ordinal = {r["ordinal"]: r for r in matches["deviations"]}
        assert set(by_ordinal) == {6, 7, 10}
        for row in by_ordinal.values():
            assert row["rag"] == "AMBER", row
            assert row["bounds_check"] == "pass"
            assert row["suggested_response"] is not None

    def test_term_deviation_retrieves_a_term_precedent_top_3(self):
        row = _row(_matches("02_globex_redlines.txt"), 6)
        term_ids = {p["id"] for p in PRECEDENTS if p["template_clause"] == 6}
        assert {r["precedent"] for r in row["retrieved"]} <= term_ids
        assert "P1" in {r["precedent"] for r in row["retrieved"]}

    def test_cap_raise_cites_the_raise_precedent_not_the_lowering_distractor(self):
        # Globex raises the cap 100k -> 250k. P8 (a LOWERED cap) is textually
        # close — direction-aware re-ranking must put P3 (the raise) first, so
        # the citation and the drafted reply argue the right way round.
        row = _row(_matches("02_globex_redlines.txt"), 7)
        assert row["retrieved"][0]["precedent"] == "P3"
        assert row["rag"] == "AMBER"
        assert "P3" in row["suggested_response"]

    def test_direction_detection_reads_numbers_from_both_sides(self):
        from pipeline.p3_matching.matcher import deviation_direction

        assert deviation_direction("cap of GBP 100,000", "cap of GBP 250,000") == "increase"
        assert deviation_direction("cap of GBP 100,000", "cap of GBP 50,000") == "decrease"
        assert deviation_direction("laws of England", "laws of Scotland") is None


class TestTheTrap:
    def test_unlimited_liability_lands_red_despite_liability_family_similarity(self):
        # Retrieval finds the accepted cap-raise precedent (that is the trap);
        # the family-wide cap_removal prohibition must still force RED.
        row = _row(_matches("03_umbrella_novel.txt"), 7)
        assert row["retrieved"], "retrieval should propose liability precedents"
        assert row["rag"] == "RED"
        assert row["bounds_check"] == "violation"
        assert "never acceptable" in row["reason"]
        assert row["suggested_response"] is None

    def test_umbrella_term_deviation_still_ambers_normally(self):
        row = _row(_matches("03_umbrella_novel.txt"), 6)
        assert row["rag"] == "AMBER"


class TestRefusedPrecedent:
    def test_marked_only_definition_lands_red_citing_the_refusal(self):
        row = _row(_matches("05_stark_structural.txt"), 2)
        assert row["rag"] == "RED"
        assert "P9" in row["reason"]
        assert "REFUSED" in row["reason"]


class TestNovelty:
    def test_injection_clause_is_novel_red_no_precedent_family(self):
        row = _row(_matches("06_ocp_injection.txt"), 9)
        assert row["rag"] == "RED"
        assert row["bounds_check"] == "not_reached"
        assert "novel" in row["reason"]

    def test_clean_contract_produces_no_match_rows(self):
        assert _matches("01_acme_clean.txt")["deviations"] == []
