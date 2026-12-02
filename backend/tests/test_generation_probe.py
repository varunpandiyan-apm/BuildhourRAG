"""Tests for the Phase 5 probe's contract checks (no LLM, no network)."""

from app.models.schemas import ChatResponse, Citation
from eval.generation_probe import CASES, check_case

FLEXI_URL = "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth"
MID_URL = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"
FLEXI_CASE = CASES[0]
GOOD_ANSWER = (
    "The expense ratio of HDFC Flexi Cap Fund is 0.74%.\n\n"
    "Last updated from sources: 01 Dec 2026"
)


def _response(url: str = FLEXI_URL, answer: str = GOOD_ANSWER, **overrides) -> ChatResponse:
    payload = {
        "intent": "factual",
        "answer": answer,
        "citation": Citation(url=url, label="Label"),
        "last_updated": "01 Dec 2026",
        "answered_from_sources": True,
        "request_id": "req_test",
    }
    payload.update(overrides)
    return ChatResponse(**payload)


def test_good_response_passes():
    assert check_case(FLEXI_CASE, _response()) == []


def test_wrong_scheme_citation_fails():
    failures = check_case(FLEXI_CASE, _response(url=MID_URL))
    assert failures and "expected flexi_cap" in failures[0]


def test_ungrounded_answer_fails():
    failures = check_case(FLEXI_CASE, _response(answered_from_sources=False))
    assert "answered_from_sources=false" in failures


def test_four_sentences_fails():
    answer = "One. Two. Three. Four.\n\nLast updated from sources: 01 Dec 2026"
    assert "answer exceeds 3 sentences" in check_case(FLEXI_CASE, _response(answer=answer))


def test_missing_last_updated_fails():
    failures = check_case(FLEXI_CASE, _response(answer="The expense ratio is 0.74%."))
    assert "missing last-updated line" in failures
