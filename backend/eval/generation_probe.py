"""Phase 5 generation probe — the five DoD questions end to end.

Runs retrieval, generation and validation through the real service, then checks
the contract (grounded, allowlisted citation for the right scheme, 3-sentence
cap, last-updated line) and reports latency.

Requires GROQ_API_KEY in backend/.env. Facts themselves still need a human
glance at the cited page; the probe prints what to verify.

    python eval/generation_probe.py
    python eval/generation_probe.py --json results.json
    python eval/generation_probe.py --strict      # also fail if P50 >= 4 s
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
from app.rag.corpus import CORPUS  # noqa: E402
from app.rag.generator import GenerationError  # noqa: E402
from app.rag.validator import count_sentences  # noqa: E402
from app.services.chat_service import handle_turn  # noqa: E402

# One factual question per corpus page (the P5 DoD).
CASES: tuple[dict[str, str], ...] = (
    {"scheme": "flexi_cap", "question": "What is the expense ratio of HDFC Flexi Cap Fund?",
     "verify": "expense ratio %"},
    {"scheme": "large_cap", "question": "What is the exit load for HDFC Large Cap Fund?",
     "verify": "exit load terms"},
    {"scheme": "mid_cap", "question": "What is the minimum SIP for HDFC Mid Cap Fund?",
     "verify": "minimum SIP amount"},
    {"scheme": "elss", "question": "What is the lock-in period for HDFC ELSS Tax Saver?",
     "verify": "3-year lock-in"},
    {"scheme": "amc", "question": "What is the total AUM of HDFC Mutual Fund?",
     "verify": "AUM figure"},
)

URL_TO_SCHEME = {scheme.url: scheme.scheme_id for scheme in CORPUS}
LAST_UPDATED_PREFIX = "Last updated from sources:"


def check_case(case: dict, response) -> list[str]:
    """Automatic contract checks; content correctness stays manual."""
    failures: list[str] = []
    if response.intent != "factual":
        failures.append(f"intent={response.intent} (expected factual)")
    if not response.answered_from_sources:
        failures.append("answered_from_sources=false")
    if response.citation is None:
        failures.append("missing citation")
        return failures

    cited = URL_TO_SCHEME.get(response.citation.url)
    if cited != case["scheme"]:
        failures.append(f"citation={cited or response.citation.url} (expected {case['scheme']})")
    if count_sentences(response.answer.split(LAST_UPDATED_PREFIX)[0]) > 3:
        failures.append("answer exceeds 3 sentences")
    if LAST_UPDATED_PREFIX not in response.answer:
        failures.append("missing last-updated line")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 5 generation probe")
    parser.add_argument("--json", metavar="PATH", help="write results as JSON")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="also exit non-zero when median latency is 4 s or more",
    )
    args = parser.parse_args(argv)

    if not sys.stdout.isatty():
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001 - best effort on Windows consoles
            pass

    settings = get_settings()
    if not settings.groq_api_key:
        print("GROQ_API_KEY is not configured in backend/.env — nothing to call.")
        print("Set it, then re-run this probe. Retrieval-only checks still work: "
              "python eval/retrieval_probe.py --checks")
        return 2

    rows: list[dict] = []
    failures = 0
    latencies: list[float] = []

    for case in CASES:
        started = time.perf_counter()
        try:
            response = handle_turn(case["question"], settings=settings)
        except GenerationError as exc:
            failures += 1
            print(f"\nQ: {case['question']}\n   FAIL  generation error: {exc}")
            rows.append({"question": case["question"], "scheme": case["scheme"], "error": str(exc)})
            continue
        elapsed_ms = (time.perf_counter() - started) * 1000
        latencies.append(elapsed_ms)

        case_failures = check_case(case, response)
        failures += bool(case_failures)
        status = "FAIL" if case_failures else "PASS"

        print(f"\nQ: {case['question']}")
        print(
            f"   {status}  intent={response.intent}  "
            f"answered={response.answered_from_sources}  {elapsed_ms:.0f} ms"
        )
        print(f"   citation: {response.citation.url}")
        print(f"   answer:   {response.answer!r}")
        print(f"   verify:   open the citation and confirm the {case['verify']}")
        for failure in case_failures:
            print(f"   -> {failure}")

        rows.append(
            {
                "question": case["question"],
                "scheme": case["scheme"],
                "status": status,
                "failures": case_failures,
                "intent": response.intent,
                "answered_from_sources": response.answered_from_sources,
                "citation_url": response.citation.url,
                "citation_label": response.citation.label,
                "answer": response.answer,
                "elapsed_ms": round(elapsed_ms, 1),
            }
        )

    p50 = statistics.median(latencies) if latencies else None
    print("\n" + "-" * 60)
    print(f"contract checks: {len(CASES) - failures}/{len(CASES)} passed")
    if p50 is not None:
        print(f"latency: P50 {p50:.0f} ms  max {max(latencies):.0f} ms  (target P50 < 4000 ms)")
        if p50 >= 4000 and args.strict:
            print("FAIL  P50 latency is at or above 4 s")
            failures += 1

    if args.json:
        summary = {
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "model": settings.groq_model,
            "p50_ms": round(p50, 1) if p50 is not None else None,
            "passed": len(CASES) - failures,
            "total": len(CASES),
            "cases": rows,
        }
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(summary, handle, indent=2, ensure_ascii=False)
        print(f"wrote {args.json}")

    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
