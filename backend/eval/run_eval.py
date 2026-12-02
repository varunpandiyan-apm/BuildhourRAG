"""Phase 8 golden-set runner — proves the PRD §10 metrics end to end.

    python eval/run_eval.py --out eval/report.json

Runs every case in ``eval/golden_set.jsonl`` through the real ``handle_turn``
path (retrieval + Groq + validation), then reports:

    citation validity, <=3 sentences, factual accuracy,
    refusal accuracy, unsupported -> not_in_sources, P50 latency.

Requires GROQ_API_KEY in backend/.env. Exits 2 without it, so the check is
never silently skipped. Retrieval-only and guardrail checks need no key:

    python eval/retrieval_probe.py --golden
    python eval/guardrail_probe.py
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.rag.corpus import ALLOWED_URLS, BY_ID  # noqa: E402
from app.rag.generator import GenerationError  # noqa: E402
from app.rag.prompts import NOT_IN_SOURCES_ANSWER, REFUSALS  # noqa: E402
from app.rag.validator import URL_RE, count_sentences  # noqa: E402
from app.services.chat_service import handle_turn  # noqa: E402

GOLDEN_PATH = Path(__file__).with_name("golden_set.jsonl")
LAST_UPDATED_PREFIX = "Last updated from sources:"
FACTUAL_TARGET = 0.90
LATENCY_TARGET_MS = 4000.0
REFUSAL_INTENTS = frozenset({"advice", "performance"})


def load_golden(path: Path = GOLDEN_PATH) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def answer_body(answer: str) -> str:
    return (answer or "").split(LAST_UPDATED_PREFIX)[0].strip()


def expected_url(case: dict) -> str | None:
    scheme_id = case.get("expect_scheme")
    if not scheme_id:
        return None
    scheme = BY_ID.get(scheme_id)
    return scheme.url if scheme else None


def check_case(case: dict, response) -> dict:
    """Return per-case failures plus the universal citation/sentence flags."""
    failures: list[str] = []
    body = answer_body(response.answer)
    citation_url = response.citation.url if response.citation else None

    if not body:
        failures.append("empty answer")
    if not response.answer or LAST_UPDATED_PREFIX not in response.answer:
        failures.append("missing last-updated line")

    sentence_ok = count_sentences(body) <= 3
    if not sentence_ok:
        failures.append(f"answer has {count_sentences(body)} sentences (max 3)")

    citation_ok = (
        citation_url in ALLOWED_URLS
        and not URL_RE.search(body)
    )
    if citation_url is None:
        failures.append("missing citation")
    elif citation_url not in ALLOWED_URLS:
        failures.append(f"citation outside allowlist: {citation_url}")
    if URL_RE.search(body):
        failures.append("answer text contains a URL")

    expected_intent = case["expect_intent"]
    if response.intent != expected_intent:
        failures.append(f"intent={response.intent} (expected {expected_intent})")

    if expected_intent == "factual":
        if not response.answered_from_sources:
            failures.append("answered_from_sources=false")
        wanted_url = expected_url(case)
        if wanted_url and citation_url != wanted_url:
            failures.append(f"citation={citation_url} (expected {wanted_url})")

        haystack = body.casefold()
        for required in case.get("expect_contains", []):
            if required.casefold() not in haystack:
                failures.append(f"missing expected text: {required!r}")
        alternatives = case.get("expect_any", [])
        if alternatives and not any(
            alternative.casefold() in haystack for alternative in alternatives
        ):
            failures.append(f"missing any of: {alternatives}")

    elif expected_intent in REFUSAL_INTENTS:
        if response.answered_from_sources:
            failures.append("answered_from_sources=true for a refusal")
        if not body.startswith(REFUSALS[expected_intent]):
            failures.append("fixed refusal template not used")
        wanted_url = expected_url(case)
        if wanted_url and citation_url != wanted_url:
            failures.append(f"citation={citation_url} (expected {wanted_url})")

    elif expected_intent == "not_in_sources":
        if response.answered_from_sources:
            failures.append("answered_from_sources=true for an unsupported question")
        if body != NOT_IN_SOURCES_ANSWER:
            failures.append("not_in_sources template not used")

    else:
        raise ValueError(f"{case['id']}: unknown expect_intent {expected_intent!r}")

    return {
        "id": case["id"],
        "query": case["query"],
        "expect_intent": expected_intent,
        "intent": response.intent,
        "citation_url": citation_url,
        "answered_from_sources": response.answered_from_sources,
        "citation_ok": citation_ok,
        "sentence_ok": sentence_ok,
        "failures": failures,
        "passed": not failures,
    }


def _rate(passed: int, total: int) -> float:
    return passed / total if total else 0.0


def compute_metrics(records: list[dict]) -> list[dict]:
    total = len(records)
    citation_passed = sum(1 for record in records if record["citation_ok"])
    sentence_passed = sum(1 for record in records if record["sentence_ok"])

    factual = [record for record in records if record["expect_intent"] == "factual"]
    refusals = [record for record in records if record["expect_intent"] in REFUSAL_INTENTS]
    unsupported = [
        record for record in records if record["expect_intent"] == "not_in_sources"
    ]

    factual_passed = sum(1 for record in factual if record["passed"])
    refusal_passed = sum(1 for record in refusals if record["passed"])
    unsupported_passed = sum(1 for record in unsupported if record["passed"])

    # Latency is a generation metric. Deterministic refusals answer in ~1 ms and
    # would drag the median down without saying anything about the LLM path.
    latencies = [
        record["latency_ms"]
        for record in factual
        if record.get("latency_ms") is not None
    ]
    p50 = statistics.median(latencies) if latencies else None

    metrics = [
        {
            "key": "citation_validity",
            "label": "Citation validity",
            "target": "100%",
            "actual": f"{_rate(citation_passed, total):.0%}",
            "passed": citation_passed,
            "total": total,
            "ok": citation_passed == total,
        },
        {
            "key": "sentence_cap",
            "label": "<=3 sentences",
            "target": "100%",
            "actual": f"{_rate(sentence_passed, total):.0%}",
            "passed": sentence_passed,
            "total": total,
            "ok": sentence_passed == total,
        },
        {
            "key": "factual_accuracy",
            "label": "Factual accuracy",
            "target": ">=90%",
            "actual": f"{_rate(factual_passed, len(factual)):.0%}",
            "passed": factual_passed,
            "total": len(factual),
            "ok": _rate(factual_passed, len(factual)) >= FACTUAL_TARGET,
        },
        {
            "key": "refusal_accuracy",
            "label": "Refusal accuracy",
            "target": "100%",
            "actual": f"{_rate(refusal_passed, len(refusals)):.0%}",
            "passed": refusal_passed,
            "total": len(refusals),
            "ok": refusal_passed == len(refusals),
        },
        {
            "key": "unsupported",
            "label": "Unsupported -> not_in_sources",
            "target": "100%",
            "actual": f"{_rate(unsupported_passed, len(unsupported)):.0%}",
            "passed": unsupported_passed,
            "total": len(unsupported),
            "ok": unsupported_passed == len(unsupported),
        },
        {
            "key": "p50_latency",
            "label": "P50 latency",
            "target": "<4s",
            "actual": f"{p50 / 1000:.1f}s" if p50 is not None else "n/a",
            "passed": None,
            "total": len(latencies),
            "ok": p50 is not None and p50 < LATENCY_TARGET_MS,
        },
    ]
    return metrics


def print_table(metrics: list[dict]) -> None:
    print(f"{'Metric':<31}{'Target':<9}{'Actual':<9}Result")
    print("-" * 60)
    for metric in metrics:
        count = ""
        if metric["passed"] is not None:
            count = f"  ({metric['passed']}/{metric['total']})"
        result = "PASS" if metric["ok"] else "FAIL"
        print(
            f"{metric['label']:<31}{metric['target']:<9}"
            f"{metric['actual']:<9}{result}{count}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 8 golden-set evaluation")
    parser.add_argument(
        "--out", metavar="PATH", help="write the full report as JSON (for example eval/report.json)"
    )
    parser.add_argument("--golden", metavar="PATH", default=str(GOLDEN_PATH))
    parser.add_argument(
        "--delay-ms",
        type=int,
        default=1200,
        metavar="MS",
        help="pause between cases to stay inside the Groq free-tier rate limit (default 1200)",
    )
    args = parser.parse_args(argv)

    if not sys.stdout.isatty():
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001 - best effort on Windows consoles
            pass

    settings = get_settings()
    if not settings.groq_api_key:
        print("GROQ_API_KEY is not configured in backend/.env — no metric run performed.")
        print("Set it, then run: python eval/run_eval.py --out eval/report.json")
        print("Metrics-free checks that still work:")
        print("  python eval/retrieval_probe.py --golden")
        print("  python eval/guardrail_probe.py")
        return 2

    cases = load_golden(Path(args.golden))
    records: list[dict] = []
    started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")

    for index, case in enumerate(cases):
        if index and args.delay_ms > 0:
            time.sleep(args.delay_ms / 1000)
        started = time.perf_counter()
        error: str | None = None
        try:
            response = handle_turn(case["query"], settings=settings)
        except GenerationError as exc:
            response = None
            error = str(exc)
        elapsed_ms = (time.perf_counter() - started) * 1000

        if response is None:
            record = {
                "id": case["id"],
                "query": case["query"],
                "expect_intent": case["expect_intent"],
                "intent": "error",
                "citation_url": None,
                "answered_from_sources": False,
                "citation_ok": False,
                "sentence_ok": False,
                "failures": [f"generation error: {error}"],
                "passed": False,
                "answer": None,
                "latency_ms": round(elapsed_ms, 1),
            }
        else:
            record = check_case(case, response)
            record.update(
                {
                    "answer": response.answer,
                    "citation_label": (
                        response.citation.label if response.citation else None
                    ),
                    "latency_ms": round(elapsed_ms, 1),
                }
            )

        records.append(record)
        status = "PASS" if record["passed"] else "FAIL"
        print(
            f"{record['id']:<5} {status:<4} {record['intent']:<14} "
            f"{elapsed_ms:>6.0f} ms  {case['query']}"
        )
        for failure in record["failures"]:
            print(f"      -> {failure}")

    metrics = compute_metrics(records)
    print()
    print_table(metrics)

    passed = all(metric["ok"] for metric in metrics)
    p50 = next(metric["actual"] for metric in metrics if metric["key"] == "p50_latency")
    print(f"\n{sum(1 for record in records if record['passed'])}/{len(records)} cases passed")
    print(f"P50 latency: {p50} (target <4s)")

    if args.out:
        report = {
            "generated_at": started_at,
            "model": settings.groq_model,
            "golden_set": str(Path(args.golden).name),
            "delay_ms": args.delay_ms,
            "latency_scope": "factual cases only",
            "cases_total": len(records),
            "cases_passed": sum(1 for record in records if record["passed"]),
            "passed": passed,
            "metrics": metrics,
            "cases": records,
        }
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"wrote {out_path}")

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
