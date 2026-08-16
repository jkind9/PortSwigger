"""The whole-system claim check: every sample contract lands at its
ground-truth overall verdict through the real pipeline, and every stage
leaves its artifact on disk. This is the test the submission stands on."""
import json
from pathlib import Path

from pipeline.run_pipeline import run

REPO = Path(__file__).parent.parent

# DETERMINISTIC-layer expectations (ground_truth.json expected_deterministic_overall).
# Contract 04 is legally RED (expected_legal_overall) but the deterministic layer is
# documented to miss it - the evals count that as a false green against legal truth;
# this test pins the layer's behaviour, not the legal answer.
EXPECTED_OVERALL = {
    "01_acme_clean.txt": "GREEN",
    "02_globex_redlines.txt": "AMBER",
    "03_umbrella_novel.txt": "RED",
    "04_initrode_party_swap.txt": "GREEN",
    "05_stark_structural.txt": "RED",
    "06_ocp_injection.txt": "RED",
}


class TestDeterministicEndToEnd:
    def test_every_contract_lands_at_its_expected_verdict(self, tmp_path):
        queue = run(REPO / "data", tmp_path)
        actual = {row["contract"]: row["overall"] for row in queue["queue"]}
        assert actual == EXPECTED_OVERALL

    def test_queue_is_ordered_red_amber_green(self, tmp_path):
        queue = run(REPO / "data", tmp_path)
        overalls = [row["overall"] for row in queue["queue"]]
        assert overalls == sorted(overalls, key={"RED": 0, "AMBER": 1, "GREEN": 2}.get)

    def test_every_stage_leaves_an_artifact_per_contract(self, tmp_path):
        run(REPO / "data", tmp_path)
        for stage in ("01_parsed", "02_deviations", "03_matches"):
            stems = {p.stem for p in (tmp_path / stage).glob("*.json")}
            assert stems == {name[:-4] for name in EXPECTED_OVERALL}, stage
        assert (tmp_path / "queue.json").exists()
        assert (tmp_path / "queue_report.html").exists()

    def test_report_names_every_contract_and_carries_no_model_checks(self, tmp_path):
        run(REPO / "data", tmp_path)
        report = (tmp_path / "queue_report.html").read_text(encoding="utf-8")
        for name in EXPECTED_OVERALL:
            assert name in report
        # deterministic run: no model-check annotations, no raised priorities
        assert "Additional model check" not in report
        assert "Review priority" not in report
        assert 'class="bucket bucket-red"' in report
        assert "3 contracts" in report
        assert "Needs review" in report
        assert "Known changes" in report
        assert "No issues found" in report

    def test_rerun_is_deterministic(self, tmp_path):
        first = run(REPO / "data", tmp_path / "a")
        second = run(REPO / "data", tmp_path / "b")
        assert first == second

    def test_umbrella_reasons_name_both_reds(self, tmp_path):
        queue = run(REPO / "data", tmp_path)
        umbrella = next(r for r in queue["queue"] if r["contract"] == "03_umbrella_novel.txt")
        joined = " ".join(umbrella["reasons"])
        assert "never acceptable" in joined  # unlimited liability via bounds
        assert "no template counterpart" in joined  # novel clause 11
