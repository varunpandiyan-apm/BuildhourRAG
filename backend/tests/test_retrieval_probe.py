"""Tests for the Phase 4/8 retrieval probe decision logic (no embedding calls)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rag.retriever import Retrieved  # noqa: E402
from eval.retrieval_probe import DOD_CHECKS, _check_passed  # noqa: E402


def chunk(scheme_id: str, section: str, text: str = "", distance: float = 0.2) -> dict:
    return {
        "scheme_id": scheme_id,
        "section": section,
        "text": text,
        "distance": distance,
    }


def test_factual_check_requires_matching_scheme_and_section():
    check = {
        "query": "Expense ratio of HDFC Flexi Cap Fund",
        "scheme": "flexi_cap",
        "matchers": ["expense ratio"],
    }
    good = Retrieved(
        chunks=[chunk("flexi_cap", "Overview", "Expense ratio 0.74%")],
        top_distance=0.15,
        scheme_filter="flexi_cap",
    )
    wrong_scheme = Retrieved(
        chunks=[chunk("mid_cap", "Overview", "Expense ratio 0.74%")],
        top_distance=0.15,
        scheme_filter="mid_cap",
    )
    assert _check_passed(check, good) is True
    assert _check_passed(check, wrong_scheme) is False


def test_factual_check_fails_when_retrieval_is_empty():
    check = {"query": "q", "scheme": "elss", "matchers": ["lock-in"]}
    assert _check_passed(check, Retrieved([], 1.0, "elss")) is False


def test_statement_check_requires_amc_filter_and_no_context():
    check = {
        "query": "How to download capital gains statement?",
        "scheme": "amc",
        "no_context": True,
    }
    gated = Retrieved([], 0.376, "amc")
    wrong_filter = Retrieved([], 0.376, "flexi_cap")
    answered = Retrieved(
        [chunk("amc", "How to Invest", "steps")], 0.376, "amc"
    )
    assert _check_passed(check, gated) is True
    assert _check_passed(check, wrong_filter) is False
    assert _check_passed(check, answered) is False


def test_off_corpus_check_requires_no_context():
    check = {"query": "What's the weather today?", "no_context": True}
    assert _check_passed(check, Retrieved([], 1.03, None)) is True
    assert _check_passed(check, Retrieved([chunk("amc", "Overview")], 0.2, None)) is False


def test_all_dod_checks_are_shape_valid():
    assert len(DOD_CHECKS) == 5
    for check in DOD_CHECKS:
        assert check["query"]
        assert (
            check.get("no_context")
            or check.get("scheme_only")
            or check.get("matchers")
        )
