"""Roll-up rules: worst clause wins, structural findings are RED rows, and
"nothing flagged" is not the same claim as "safe to fast-track"."""
import pytest

from pipeline.p4_prioritisation import (
    build_queue,
    contract_result,
    effective_rag,
    render_report,
    worst,
)

HEADINGS = {n: f"H{n}" for n in range(1, 11)}
HEADINGS[5] = "Compelled Disclosure"


def _dev_art(clauses=(), missing=(), unmatched=(), anomalies=(), green=False, doc_type="nda"):
    return {
        "source_file": "x.txt",
        "counterparty": "X Ltd",
        "doc_type": doc_type,
        "anomalies": list(anomalies),
        "clauses": list(clauses),
        "missing_template_clauses": list(missing),
        "unmatched_contract_clauses": list(unmatched),
        "green_preconditions_met": green,
    }


def _clause(ordinal, status="match", template_clause=None, similarity=1.0):
    return {
        "ordinal": ordinal, "heading": f"H{ordinal}", "text": "t",
        "template_clause": template_clause or ordinal,
        "similarity": similarity, "status": status,
        "delta": None if status == "match" else "old: a | new: b",
    }


def _match_row(ordinal, rag, template_clause=None):
    return {
        "ordinal": ordinal, "template_clause": template_clause or ordinal,
        "retrieved": [], "bounds_check": "pass" if rag == "AMBER" else "violation",
        "rag": rag, "reason": f"reason-{ordinal}",
        "suggested_response": "do X" if rag == "AMBER" else None,
    }


class TestWorst:
    def test_red_beats_amber_beats_green(self):
        assert worst(["GREEN", "RED", "AMBER"]) == "RED"
        assert worst(["GREEN", "AMBER"]) == "AMBER"
        assert worst(["GREEN"]) == "GREEN"

    def test_empty_is_green(self):
        assert worst([]) == "GREEN"

    def test_unknown_value_raises(self):
        with pytest.raises(ValueError, match="unknown RAG"):
            worst(["GREEN", "PURPLE"])


class TestContractResult:
    def test_all_matches_with_preconditions_is_green(self):
        art = _dev_art(clauses=[_clause(1), _clause(2)], green=True)
        result = contract_result(art, {"source_file": "x.txt", "deviations": []}, HEADINGS)
        assert result["overall"] == "GREEN"
        assert result["reasons"] == []

    def test_single_red_deviation_makes_contract_red(self):
        art = _dev_art(clauses=[_clause(1), _clause(7, status="deviation")])
        matches = {"source_file": "x.txt", "deviations": [_match_row(7, "RED")]}
        assert contract_result(art, matches, HEADINGS)["overall"] == "RED"

    def test_ambers_only_make_contract_amber(self):
        art = _dev_art(clauses=[_clause(6, status="deviation")])
        matches = {"source_file": "x.txt", "deviations": [_match_row(6, "AMBER")]}
        assert contract_result(art, matches, HEADINGS)["overall"] == "AMBER"

    def test_missing_template_clause_is_a_red_finding_naming_the_clause(self):
        art = _dev_art(clauses=[_clause(1)], missing=[5])
        result = contract_result(art, {"source_file": "x.txt", "deviations": []}, HEADINGS)
        assert result["overall"] == "RED"
        assert any("Compelled Disclosure" in f["detail"] for f in result["findings"])

    def test_unmatched_contract_clause_is_a_red_finding(self):
        art = _dev_art(clauses=[_clause(1)], unmatched=[11])
        result = contract_result(art, {"source_file": "x.txt", "deviations": []}, HEADINGS)
        assert result["overall"] == "RED"

    def test_anomaly_with_clean_clauses_is_amber_never_green(self):
        art = _dev_art(
            clauses=[_clause(1)],
            anomalies=[{"code": "duplicate_ordinal", "detail": "clause 3 twice"}],
        )
        result = contract_result(art, {"source_file": "x.txt", "deviations": []}, HEADINGS)
        assert result["overall"] == "AMBER"

    def test_unmet_preconditions_alone_block_green(self):
        art = _dev_art(clauses=[_clause(1)], green=False)
        result = contract_result(art, {"source_file": "x.txt", "deviations": []}, HEADINGS)
        assert result["overall"] == "AMBER"

    def test_liability_amber_outweighs_notice_amber(self):
        liability = _dev_art(clauses=[_clause(7, status="deviation")])
        notices = _dev_art(clauses=[_clause(8, status="deviation")])
        r_liab = contract_result(
            liability, {"source_file": "x.txt", "deviations": [_match_row(7, "AMBER")]}, HEADINGS
        )
        r_not = contract_result(
            notices, {"source_file": "x.txt", "deviations": [_match_row(8, "AMBER")]}, HEADINGS
        )
        assert r_liab["amber_weight"] > r_not["amber_weight"]


class TestQueueOrder:
    def test_red_then_amber_by_weight_then_green(self):
        def named(result, name):
            return {**result, "contract": name}

        green = named(
            contract_result(
                _dev_art(clauses=[_clause(1)], green=True),
                {"source_file": "x.txt", "deviations": []}, HEADINGS,
            ), "green.txt",
        )
        red = named(
            contract_result(
                _dev_art(clauses=[_clause(7, status="deviation")]),
                {"source_file": "x.txt", "deviations": [_match_row(7, "RED")]}, HEADINGS,
            ), "red.txt",
        )
        amber_liab = named(
            contract_result(
                _dev_art(clauses=[_clause(7, status="deviation")]),
                {"source_file": "x.txt", "deviations": [_match_row(7, "AMBER")]}, HEADINGS,
            ), "amber_liability.txt",
        )
        amber_notice = named(
            contract_result(
                _dev_art(clauses=[_clause(8, status="deviation")]),
                {"source_file": "x.txt", "deviations": [_match_row(8, "AMBER")]}, HEADINGS,
            ), "amber_notice.txt",
        )
        queue = build_queue([green, amber_notice, red, amber_liab])
        assert [q["contract"] for q in queue["queue"]] == [
            "red.txt", "amber_liability.txt", "amber_notice.txt", "green.txt",
        ]
        assert [q["position"] for q in queue["queue"]] == [1, 2, 3, 4]

    def test_second_opinion_moves_a_green_up_without_rewriting_its_verdict(self):
        def contract(name, **extra):
            base = contract_result(
                _dev_art(clauses=[_clause(1)], green=True),
                {"source_file": "x.txt", "deviations": []}, HEADINGS,
            )
            return {**base, "contract": name, **extra}

        plain_green = contract("plain_green.txt")
        flagged_green = contract("flagged_green.txt", second_opinion="RED")
        queue = build_queue([plain_green, flagged_green])
        first, second = queue["queue"]
        assert first["contract"] == "flagged_green.txt"
        assert first["overall"] == "GREEN"  # base verdict untouched
        assert first["second_opinion"] == "RED"
        assert second["second_opinion"] is None
        assert effective_rag({"overall": "RED", "second_opinion": "AMBER"}) == "RED"
        assert effective_rag({"overall": "AMBER", "second_opinion": "AMBER"}) == "AMBER"

        red_name = "stale.txt"
        stale = {
            "queue": [{
                "position": 1,
                "contract": red_name,
                "counterparty": "Stale Ltd",
                "overall": "RED",
                "second_opinion": "AMBER",
                "reasons": ["red stays red"],
            }]
        }
        report = render_report(
            stale,
            [{
                "contract": red_name,
                "counterparty": "Stale Ltd",
                "clauses": [],
                "findings": [],
            }],
        )
        red_start = report.index('<details class="bucket bucket-red"')
        amber_start = report.index('<details class="bucket bucket-amber"')
        green_start = report.index('<details class="bucket bucket-green"')
        red_section = report[red_start:amber_start]
        amber_section = report[amber_start:green_start]
        assert '<span class="bucket-count">1 contract</span>' in red_section
        assert '<span class="bucket-count">0 contracts</span>' in amber_section
        assert "Review priority" not in report
