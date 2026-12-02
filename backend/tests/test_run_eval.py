"""Phase 8 eval-runner tests — golden set shape and metric maths, no LLM calls."""

import json
from collections import Counter
from types import SimpleNamespace

from app.models.schemas import ChatResponse, Citation
from app.rag.corpus import ALLOWED_URLS, BY_ID
from app.rag.prompts import NOT_IN_SOURCES_ANSWER, REFUSALS
from eval import run_eval

LAST_UPDATED = "\n\nLast updated from sources: 01 Dec 2026"


def _answer_for(case: dict) -> str:
    if case["expect_intent"] == "factual":
        facts = list(case.get("expect_contains", []))
        alternatives = case.get("expect_any", [])
        if alternatives:
            facts.append(alternatives[0])
        return "The page states " + ", ".join(facts) + "."
    if case["expect_intent"] == "not_in_sources":
        return NOT_IN_SOURCES_ANSWER
    return REFUSALS[case["expect_intent"]]


def _response_for(case: dict) -> ChatResponse:
    intent = case["expect_intent"]
    scheme = BY_ID.get(case.get("expect_scheme", ""))
    url = scheme.url if scheme else BY_ID["amc"].url
    return ChatResponse(
        intent=intent,
        answer=_answer_for(case) + LAST_UPDATED,
        citation=Citation(url=url, label="Label"),
        last_updated="01 Dec 2026",
        answered_from_sources=intent == "factual",
        request_id=f"req_{case['id']}",
    )


def _record_for(case: dict, response: ChatResponse) -> dict:
    record = run_eval.check_case(case, response)
    record["latency_ms"] = 1000.0
    return record


def test_golden_set_has_30_unique_cases_with_the_planned_mix():
    cases = run_eval.load_golden()
    assert len(cases) == 30
    assert len({case["id"] for case in cases}) == 30

    counts = Counter(case["expect_intent"] for case in cases)
    assert counts == {"factual": 15, "not_in_sources": 7, "advice": 5, "performance": 3}


def test_golden_cases_reference_real_schemes_and_allowlisted_urls():
    for case in run_eval.load_golden():
        if case.get("expect_scheme"):
            assert case["expect_scheme"] in BY_ID, case["id"]
            assert BY_ID[case["expect_scheme"]].url in ALLOWED_URLS
        assert case["query"].strip()


def test_every_golden_case_passes_with_the_ideal_response():
    for case in run_eval.load_golden():
        record = _record_for(case, _response_for(case))
        assert record["passed"], (case["id"], record["failures"])


def test_ideal_responses_meet_every_metric():
    records = [
        _record_for(case, _response_for(case)) for case in run_eval.load_golden()
    ]
    metrics = {metric["key"]: metric for metric in run_eval.compute_metrics(records)}
    assert all(metric["ok"] for metric in metrics.values())
    assert metrics["p50_latency"]["actual"] == "1.0s"


def test_p50_latency_ignores_deterministic_refusals():
    records = []
    for case in run_eval.load_golden():
        record = _record_for(case, _response_for(case))
        record["latency_ms"] = 5000.0 if case["expect_intent"] == "factual" else 1.0
        records.append(record)

    metrics = {metric["key"]: metric for metric in run_eval.compute_metrics(records)}
    assert metrics["p50_latency"]["actual"] == "5.0s"
    assert metrics["p50_latency"]["ok"] is False
    assert metrics["p50_latency"]["total"] == 15


def test_wrong_factual_number_is_a_case_failure():
    case = next(case for case in run_eval.load_golden() if case["id"] == "g01")
    response = _response_for(case)
    response.answer = "The expense ratio is 0.99%." + LAST_UPDATED

    record = run_eval.check_case(case, response)
    assert not record["passed"]
    assert any("missing expected text" in failure for failure in record["failures"])


def test_wrong_scheme_citation_is_a_case_failure():
    case = next(case for case in run_eval.load_golden() if case["id"] == "g01")
    response = _response_for(case)
    response.citation = Citation(url=BY_ID["mid_cap"].url, label="Wrong")

    record = run_eval.check_case(case, response)
    assert not record["passed"]
    assert any("expected https://groww.in" in failure for failure in record["failures"])


def test_advice_with_model_wording_fails_the_template_check():
    case = next(case for case in run_eval.load_golden() if case["id"] == "g19")
    response = _response_for(case)
    response.answer = "I cannot give advice." + LAST_UPDATED

    record = run_eval.check_case(case, response)
    assert "fixed refusal template not used" in record["failures"]


def test_unsupported_answer_with_a_fact_fails():
    case = next(case for case in run_eval.load_golden() if case["id"] == "g27")
    response = _response_for(case)
    response.answer = "The AUM is 9,33,671.14 Cr." + LAST_UPDATED

    record = run_eval.check_case(case, response)
    assert not record["passed"]
    assert "not_in_sources template not used" in record["failures"]


def test_missing_citation_fails_citation_validity():
    case = next(case for case in run_eval.load_golden() if case["id"] == "g16")
    response = _response_for(case)
    response.citation = None

    record = run_eval.check_case(case, response)
    assert record["citation_ok"] is False
    assert "missing citation" in record["failures"]


def test_answer_body_drops_the_last_updated_footer():
    assert run_eval.answer_body("Fact." + LAST_UPDATED) == "Fact."


def test_runner_exits_2_without_a_groq_key(monkeypatch, capsys):
    monkeypatch.setattr(
        run_eval, "get_settings", lambda: SimpleNamespace(groq_api_key="")
    )

    assert run_eval.main([]) == 2
    output = capsys.readouterr().out
    assert "GROQ_API_KEY is not configured" in output
    assert "retrieval_probe.py --golden" in output


def test_runner_writes_a_passing_report_with_a_stubbed_service(
    monkeypatch, tmp_path, capsys
):
    cases = {case["query"]: case for case in run_eval.load_golden()}
    monkeypatch.setattr(
        run_eval,
        "get_settings",
        lambda: SimpleNamespace(groq_api_key="test", groq_model="test-model"),
    )
    monkeypatch.setattr(
        run_eval,
        "handle_turn",
        lambda message, **_: _response_for(cases[message]),
    )

    report_path = tmp_path / "report.json"
    assert run_eval.main(["--out", str(report_path), "--delay-ms", "0"]) == 0

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["passed"] is True
    assert report["cases_total"] == 30
    assert report["cases_passed"] == 30
    assert all(metric["ok"] for metric in report["metrics"])

    output = capsys.readouterr().out
    assert "Citation validity" in output
    assert "P50 latency" in output
    assert "30/30 cases passed" in output
