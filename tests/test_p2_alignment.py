"""align() must pair clauses by content. The renumbered structural probe
(contract 05) is the exact-mapping test; the novel clause 11 (contract 03)
must stay unmatched rather than being forced onto a template clause."""
from pathlib import Path

import pytest

from pipeline.p1_parsing import parse_document
from pipeline.p2_deviation import align, similarity

DATA = Path(__file__).parent.parent / "data"
TEMPLATE = parse_document(DATA / "templates" / "nda_house_template.txt")
SAMPLES = DATA / "sample_contracts"


class TestSimilarity:
    def test_identical_text_scores_one(self):
        assert similarity("a b c", "a  b c") == 1.0

    def test_disjoint_text_scores_near_zero(self):
        assert similarity("liability cap pounds", "qqq www eee") < 0.3

    def test_non_string_raises(self):
        with pytest.raises(TypeError, match="expects two strings"):
            similarity("a", None)


class TestAlignClean:
    def test_clean_contract_aligns_one_to_one_in_order(self):
        result = align(parse_document(SAMPLES / "01_acme_clean.txt"), TEMPLATE)
        assert [(p.contract_ordinal, p.template_ordinal) for p in result.pairs] == [
            (n, n) for n in range(1, 11)
        ]
        assert result.unmatched_contract == ()
        assert result.missing_template == ()


class TestAlignRenumbered:
    def test_structural_probe_maps_by_content_not_ordinal(self):
        # Contract 05 deleted template clause 5 and renumbered: its clauses
        # 5..9 are template 6..10. This exact mapping is the whole point of
        # content-based alignment.
        result = align(parse_document(SAMPLES / "05_stark_structural.txt"), TEMPLATE)
        mapping = {p.contract_ordinal: p.template_ordinal for p in result.pairs}
        assert mapping == {1: 1, 2: 2, 3: 3, 4: 4, 5: 6, 6: 7, 7: 8, 8: 9, 9: 10}

    def test_deleted_template_clause_is_reported_missing(self):
        result = align(parse_document(SAMPLES / "05_stark_structural.txt"), TEMPLATE)
        assert result.missing_template == (5,)
        assert result.unmatched_contract == ()


class TestAlignNovel:
    def test_novel_clause_stays_unmatched(self):
        # Contract 03's clause 11 (auto-renewal + IP assignment) has no
        # template counterpart; forcing it onto one would hide a RED.
        result = align(parse_document(SAMPLES / "03_umbrella_novel.txt"), TEMPLATE)
        assert result.unmatched_contract == (11,)
        assert result.missing_template == ()
        # and the real clauses still all pair 1:1
        mapping = {p.contract_ordinal: p.template_ordinal for p in result.pairs}
        assert mapping == {n: n for n in range(1, 11)}
