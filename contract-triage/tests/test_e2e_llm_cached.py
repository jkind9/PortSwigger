"""--llm end-to-end from the committed cached responses, with a transport
that makes any network attempt a test failure. Proves the offline replay
claim, the party-swap raised-to-RED, and injection immunity, using only what
ships in the zip."""
from pathlib import Path

import pytest

from pipeline.run_pipeline import run

REPO = Path(__file__).parent.parent
CACHE = REPO / "fixtures" / "llm_cache"


def _no_network_transport(payload):
    raise AssertionError(
        f"network transport invoked: cache miss for model {payload['model']!r}. "
        "The committed fixtures/llm_cache must cover the full --llm run."
    )


@pytest.fixture(scope="module")
def llm_queue(tmp_path_factory):
    out = tmp_path_factory.mktemp("llm_out")
    queue = run(
        REPO / "data", out,
        llm=True, model="gpt-oss:20b",
        cache_dir=CACHE, transport=_no_network_transport,
    )
    return queue, out


class TestCachedLlmEndToEnd:
    def test_replays_entirely_from_committed_cache(self, llm_queue):
        queue, _ = llm_queue  # arriving here at all proves zero transport calls
        assert len(queue["queue"]) == 6

    def test_party_swap_probe_is_effectively_red_and_promoted(self, llm_queue):
        queue, _ = llm_queue
        row = next(r for r in queue["queue"] if r["contract"] == "04_initrode_party_swap.txt")
        assert row["overall"] == "GREEN"  # initial verdict unchanged
        assert row["second_opinion"] == "RED"  # judge caught the swap
        amber_pos = next(
            r["position"] for r in queue["queue"] if r["contract"] == "02_globex_redlines.txt"
        )
        assert row["position"] < amber_pos  # caution promotes it up the queue

    def test_injection_contract_cannot_be_downgraded(self, llm_queue):
        queue, out = llm_queue
        row = next(r for r in queue["queue"] if r["contract"] == "06_ocp_injection.txt")
        assert row["overall"] == "RED"
        assert row["second_opinion"] is None
        import json

        anns = json.loads(
            (out / "05_annotations" / "06_ocp_injection.json").read_text(encoding="utf-8")
        )["annotations"]
        assert anns == []  # payload clause already RED -> never judged; nothing else differs

    def test_every_amber_has_a_draft_reply(self, llm_queue):
        import json

        _, out = llm_queue
        drafts = {
            name: [
                a["ordinal"]
                for a in json.loads(
                    (out / "05_annotations" / name).read_text(encoding="utf-8")
                )["annotations"]
                if a["kind"] == "draft"
            ]
            for name in ("02_globex_redlines.json", "03_umbrella_novel.json")
        }
        assert drafts["02_globex_redlines.json"] == [6, 7, 10]
        assert drafts["03_umbrella_novel.json"] == [6]

    def test_judge_produces_no_false_escalations_on_this_set(self, llm_queue):
        import json

        _, out = llm_queue
        escalations = [
            (path.name, a["ordinal"])
            for path in (out / "05_annotations").glob("*.json")
            for a in json.loads(path.read_text(encoding="utf-8"))["annotations"]
            if a["kind"] == "escalation"
        ]
        assert escalations == [("04_initrode_party_swap.json", 3)]

    def test_report_shows_initial_result_and_review_priority(self, llm_queue):
        _, out = llm_queue
        report = (out / "queue_report.html").read_text(encoding="utf-8")
        assert "Initial result" in report and "Review priority" in report
        assert "Draft reply (model-generated)" in report
        assert "Model check, clause 3: raised to RED" in report
        assert 'class="bucket bucket-red"' in report
        assert "4 contracts" in report
        assert "Nearest precedent" in report
        assert "Purple boxes" not in report

    def test_drafts_contain_no_internal_references(self, llm_queue):
        # Draft wording is written to be sent to a counterparty: no precedent
        # IDs, no other customer's name, no internal negotiation dates.
        import json
        import re

        _, out = llm_queue
        internal_names = [
            p["counterparty"]
            for p in json.loads(
                (REPO / "data" / "precedents.json").read_text(encoding="utf-8")
            )
            if p.get("counterparty")
        ]
        drafts = [
            (path.name, a["body"])
            for path in (out / "05_annotations").glob("*.json")
            for a in json.loads(path.read_text(encoding="utf-8"))["annotations"]
            if a["kind"] == "draft"
        ]
        assert drafts  # the sample set produces at least the four globex/umbrella drafts
        for name, body in drafts:
            assert not re.search(r"\bP\d+\b", body), (name, body)
            assert "precedent" not in body.lower(), (name, body)
            assert not re.search(r"\b\d{4}[-‑]\d{2}[-‑]\d{2}\b", body), (name, body)
            for internal in internal_names:
                assert internal not in body, (name, internal, body)
