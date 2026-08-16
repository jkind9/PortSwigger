"""build_deviation_artifact() is where GREEN's preconditions become one
boolean. Each test flips exactly one precondition and asserts the gate
closes."""
from pathlib import Path

from pipeline.p1_parsing import Anomaly, Clause, ParsedDocument, parse_document
from pipeline.p2_deviation import build_deviation_artifact

DATA = Path(__file__).parent.parent / "data"
TEMPLATE = parse_document(DATA / "templates" / "nda_house_template.txt")
SAMPLES = DATA / "sample_contracts"


def _artifact(name):
    return build_deviation_artifact(parse_document(SAMPLES / name), TEMPLATE)


class TestGreenPreconditions:
    def test_clean_contract_meets_them_all(self):
        art = _artifact("01_acme_clean.txt")
        assert art["green_preconditions_met"] is True
        assert art["missing_template_clauses"] == []
        assert art["unmatched_contract_clauses"] == []
        assert all(r["status"] in ("match", "cosmetic") for r in art["clauses"])

    def test_any_deviation_closes_the_gate(self):
        art = _artifact("02_globex_redlines.txt")
        assert art["green_preconditions_met"] is False
        deviating = {r["ordinal"] for r in art["clauses"] if r["status"] == "deviation"}
        assert deviating == {6, 7, 10}

    def test_unmatched_contract_clause_closes_the_gate(self):
        art = _artifact("03_umbrella_novel.txt")
        assert art["green_preconditions_met"] is False
        assert art["unmatched_contract_clauses"] == [11]

    def test_missing_template_clause_closes_the_gate(self):
        art = _artifact("05_stark_structural.txt")
        assert art["green_preconditions_met"] is False
        assert art["missing_template_clauses"] == [5]

    def test_party_swap_probe_passes_the_deterministic_gate(self):
        # The characterised blind spot, pinned: contract 04 greens
        # deterministically; only the p5 judge can catch it.
        art = _artifact("04_initrode_party_swap.txt")
        assert art["green_preconditions_met"] is True

    def test_parse_anomaly_closes_the_gate_even_with_perfect_clauses(self):
        doc = ParsedDocument(
            source_file="synthetic.txt",
            doc_type="nda",
            title="MUTUAL NON-DISCLOSURE AGREEMENT",
            preamble="",
            counterparty=None,
            clauses=TEMPLATE.clauses,  # literally the template's own clauses
            anomalies=(Anomaly("duplicate_ordinal", "clause 3 appears twice"),),
        )
        art = build_deviation_artifact(doc, TEMPLATE)
        assert all(r["status"] == "match" for r in art["clauses"])
        assert art["green_preconditions_met"] is False

    def test_unknown_doc_type_closes_the_gate(self):
        doc = ParsedDocument(
            source_file="synthetic.txt",
            doc_type="unknown",
            title="SOMETHING ELSE",
            preamble="",
            counterparty=None,
            clauses=TEMPLATE.clauses,
            anomalies=(),
        )
        art = build_deviation_artifact(doc, TEMPLATE)
        assert art["green_preconditions_met"] is False


class TestArtifactShape:
    def test_matches_readme_contract(self):
        art = _artifact("02_globex_redlines.txt")
        assert set(art) == {
            "source_file", "counterparty", "doc_type", "anomalies", "clauses",
            "missing_template_clauses", "unmatched_contract_clauses",
            "green_preconditions_met",
        }
        row = art["clauses"][0]
        assert set(row) == {
            "ordinal", "heading", "text", "template_text", "template_clause",
            "similarity", "status", "delta",
        }

    def test_deviation_rows_carry_a_delta_with_both_sides(self):
        art = _artifact("02_globex_redlines.txt")
        term_row = next(r for r in art["clauses"] if r["ordinal"] == 6)
        assert term_row["delta"].startswith("old: ")
        assert " | new: " in term_row["delta"]
        assert "three" in term_row["delta"]
