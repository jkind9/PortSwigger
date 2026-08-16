"""The submission overview is the reviewer's front door, not a product one-pager."""
from pathlib import Path


OVERVIEW = Path(__file__).parent.parent / "submission_overview.html"


def _html() -> str:
    return OVERVIEW.read_text(encoding="utf-8")


def test_overview_has_four_deliberate_pages():
    html = _html()
    assert html.count('class="page"') == 4
    for heading in (
        "Submission map",
        "The plan",
        "What is built",
        "What happened when I tested it",
    ):
        assert heading in html


def test_overview_reports_the_exact_release_evidence():
    html = _html()
    for evidence in ("183 tests", "6/6", "1 miss", "25/26", "9 of 61"):
        assert evidence in html

    assert "Start with triage" in html
    assert "Automate approved patterns" in html


def test_overview_guides_the_reviewer_to_the_demo_and_project():
    html = _html()
    assert "DEMO.html" in html
    assert "RESULTS.md" in html
    assert "PLAN.md" in html
    assert "poc/" in html


def test_overview_avoids_known_machine_written_tells():
    lowered = _html().lower()
    assert "\u2014" not in lowered
    for phrase in ("ratchet", "flywheel", "receipts", "trap passed", "characterised blind spot"):
        assert phrase not in lowered
