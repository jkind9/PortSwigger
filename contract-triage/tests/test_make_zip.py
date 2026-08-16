"""The archive maps the project under poc/ and excludes everything else
(task history, the job brief, repo housekeeping)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from make_zip import (
    OPTIONAL_MEDIA,
    REQUIRED_MEDIA,
    ROOT_PRESENTATION,
    ROOT_README,
    poc_arcname,
    root_presentation_bytes,
    submission_entries,
)


class TestArchiveMapping:
    def test_project_files_land_under_poc(self):
        assert poc_arcname("contract-triage/pipeline/run_pipeline.py") == (
            "poc/pipeline/run_pipeline.py"
        )

    def test_task_history_is_excluded(self):
        assert poc_arcname("task_list/open/07_x.md") is None
        assert poc_arcname("task_list/README.md") is None

    def test_repo_housekeeping_is_excluded(self):
        assert poc_arcname("JD.txt") is None
        assert poc_arcname(".gitignore") is None

    def test_presentation_files_cover_the_reviewer_entry_points(self, tmp_path):
        arcnames = {arc for arc, _ in ROOT_PRESENTATION}
        assert arcnames == {
            "SUBMISSION_OVERVIEW.html",
            "PLAN.md",
            "RESULTS.md",
            "DEMO.html",
        }
        assert set(REQUIRED_MEDIA) == {"SUBMISSION_OVERVIEW.pdf"}
        assert set(OPTIONAL_MEDIA) == {"WALKTHROUGH.mp4"}
        with pytest.raises(SystemExit, match="missing required file"):
            submission_entries(tmp_path)
        (tmp_path / "SUBMISSION_OVERVIEW.pdf").write_bytes(b"")
        with pytest.raises(SystemExit, match="empty required file"):
            submission_entries(tmp_path)

    def test_root_readme_points_at_poc(self):
        assert "poc/" in ROOT_README
        assert "run_pipeline.py" in ROOT_README

    def test_root_plan_points_to_root_results(self, tmp_path):
        plan = tmp_path / "PLAN.md"
        plan.write_text(
            "Read [results](evals/results.md) and [README](README.md).",
            encoding="utf-8",
        )
        rendered = root_presentation_bytes("PLAN.md", plan).decode("utf-8")
        assert "[results](RESULTS.md)" in rendered
        assert "[README](poc/README.md)" in rendered
        assert "evals/results.md" not in rendered

    def test_complete_poc_keeps_the_overview_source_and_readme_link_working(self):
        assert poc_arcname("contract-triage/submission_overview.html") == (
            "poc/submission_overview.html"
        )
