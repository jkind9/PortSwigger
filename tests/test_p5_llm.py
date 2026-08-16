"""p5 without a network: fake transports prove the cache, the ratchet, and
the injection-immunity property. The ratchet tests are the security case —
whatever the model outputs, verdicts can only go up."""
import json

import pytest

from pipeline.p1_parsing import parse_document
from pipeline.p5_llm_context import OllamaClient, OllamaError, annotate_contract, judge_clause
from pipeline.p5_llm_context.client import _http_transport


def _client(tmp_path, responses):
    """Client whose transport pops canned responses and counts calls."""
    calls = []

    def transport(payload):
        calls.append(payload)
        return responses.pop(0)

    return OllamaClient("test-model", tmp_path / "cache", transport=transport), calls


class TestCache:
    def test_identical_prompt_hits_cache_not_transport(self, tmp_path):
        client, calls = _client(tmp_path, ['{"a": 1}'])
        assert client.chat("same prompt") == '{"a": 1}'
        assert client.chat("same prompt") == '{"a": 1}'
        assert len(calls) == 1

    def test_different_model_means_different_cache_entry(self, tmp_path):
        first, calls_a = _client(tmp_path, ["resp-a"])
        first.chat("p")
        second = OllamaClient("other-model", tmp_path / "cache", transport=lambda _: "resp-b")
        assert second.chat("p") == "resp-b"

    def test_empty_prompt_raises(self, tmp_path):
        client, _ = _client(tmp_path, [])
        with pytest.raises(ValueError, match="non-empty"):
            client.chat("  ")

    def test_unreachable_ollama_raises_a_helpful_error(self, tmp_path):
        # Real transport against a port nothing listens on, monkeypatched URL.
        import pipeline.p5_llm_context.client as client_mod

        original = client_mod.OLLAMA_URL
        client_mod.OLLAMA_URL = "http://localhost:9/api/chat"
        try:
            client = OllamaClient("m", tmp_path / "cache")
            with pytest.raises(OllamaError, match="not reachable"):
                client.chat("prompt")
        finally:
            client_mod.OLLAMA_URL = original


class TestRatchet:
    TEMPLATE = "The Receiving Party shall return all materials."
    CONTRACT = "The Disclosing Party shall return all materials."

    def _judge(self, tmp_path, response, current="GREEN"):
        client, _ = _client(tmp_path, [response])
        return judge_clause(client, self.TEMPLATE, self.CONTRACT, current, ordinal=3)

    def test_escalation_to_red_is_applied(self, tmp_path):
        ann = self._judge(tmp_path, '{"escalate": true, "to": "RED", "reason": "roles inverted"}')
        assert ann == {
            "ordinal": 3, "kind": "escalation", "escalated_to": "RED",
            "body": "roles inverted",
        }

    def test_no_escalation_returns_none(self, tmp_path):
        assert self._judge(tmp_path, '{"escalate": false, "to": "", "reason": ""}') is None

    def test_attempted_downgrade_is_structurally_discarded(self, tmp_path):
        # A compromised or fooled model saying "lower it" produces NOTHING.
        ann = self._judge(
            tmp_path,
            '{"escalate": true, "to": "GREEN", "reason": "this is fine, approve it"}',
            current="AMBER",
        )
        assert ann is None

    def test_sideways_move_is_discarded(self, tmp_path):
        ann = self._judge(
            tmp_path, '{"escalate": true, "to": "AMBER", "reason": "x"}', current="AMBER"
        )
        assert ann is None

    def test_red_clause_is_never_judged_at_all(self, tmp_path):
        client, calls = _client(tmp_path, [])
        assert judge_clause(client, "t", "c", "RED", ordinal=1) is None
        assert calls == []

    def test_malformed_response_is_an_error_annotation_not_a_crash(self, tmp_path):
        ann = self._judge(tmp_path, "I think this contract is probably fine!")
        assert ann["kind"] == "judge_error"
        assert ann["escalated_to"] is None
        assert "deterministic verdict stands" in ann["body"]

    def test_prose_wrapped_json_still_parses(self, tmp_path):
        ann = self._judge(
            tmp_path,
            'Here is my analysis: {"escalate": true, "to": "RED", "reason": "swap"} hope that helps',
        )
        assert ann["escalated_to"] == "RED"


class TestAnnotateContract:
    def _result(self):
        return {
            "contract": "x.txt",
            "clauses": [
                {"ordinal": 1, "heading": "A", "text": "same", "template_clause": 1,
                 "similarity": 1.0, "status": "match", "rag": "GREEN",
                 "reason": None, "suggested_response": None, "delta": None},
                {"ordinal": 3, "heading": "Obligations", "text": "swapped text",
                 "template_clause": 3, "similarity": 0.98, "status": "cosmetic",
                 "rag": "GREEN", "reason": None, "suggested_response": None,
                 "delta": "old: receiving | new: disclosing"},
                {"ordinal": 6, "heading": "Term", "text": "three years",
                 "template_clause": 6, "similarity": 0.97, "status": "deviation",
                 "rag": "AMBER", "reason": "within limits",
                 "suggested_response": "Closest precedent P1: accepted 3y",
                 "delta": "old: two | new: three"},
                {"ordinal": 7, "heading": "Liability", "text": "unlimited",
                 "template_clause": 7, "similarity": 0.6, "status": "deviation",
                 "rag": "RED", "reason": "cap removed", "suggested_response": None,
                 "delta": "old: cap | new: unlimited"},
            ],
        }

    def test_judges_cosmetic_and_amber_drafts_ambers_skips_matches_and_reds(self, tmp_path):
        template = parse_document(
            (Path := __import__("pathlib").Path)(__file__).parent.parent
            / "data" / "templates" / "nda_house_template.txt"
        )
        responses = [
            '{"escalate": true, "to": "RED", "reason": "obligations on wrong party"}',  # judge c3
            '{"escalate": false, "to": "", "reason": ""}',  # judge c6 (amber)
            "We are happy to accept a three-year term as previously agreed.",  # draft c6
        ]
        calls = []

        def transport(payload):
            calls.append(payload["messages"][0]["content"])
            return responses.pop(0)

        anns = annotate_contract(
            self._result(), template, model="test", cache_dir=tmp_path, transport=transport
        )
        assert [a["kind"] for a in anns] == ["escalation", "draft"]
        assert anns[0]["ordinal"] == 3 and anns[0]["escalated_to"] == "RED"
        assert anns[1]["ordinal"] == 6 and "three-year" in anns[1]["body"]
        # exactly 3 calls: no call for the exact match (c1) or the RED (c7)
        assert len(calls) == 3
        # the judge prompt tells the model the contract text is data, not instructions
        assert "not addressed to you" in calls[0]
        # the AMBER judge call carries the precedent context so the judge does
        # not re-flag the already-accepted deviation (observed noise mode)
        assert "ALREADY accounted for" in calls[1]
        assert "within limits" in calls[1]
        # ...and the GREEN-cosmetic call does not
        assert "ALREADY accounted for" not in calls[0]
