"""Retrieval-only harness — tune Stage 4 without spending LLM calls.

    python eval/retrieval_probe.py "expense ratio of hdfc flexi cap"
    python eval/retrieval_probe.py --golden
    python eval/retrieval_probe.py --checks
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.rag.retriever import Retrieved, detect_section, resolve_scheme, retrieve  # noqa: E402

GOLDEN_PATH = Path(__file__).with_name("retrieval_golden.jsonl")
TARGET_HIT_RATE = 0.90

# Implementation.md §4 Definition of Done (checked against the real corpus).
DOD_CHECKS: tuple[dict, ...] = (
    {
        "query": "Expense ratio of HDFC Flexi Cap Fund",
        "scheme": "flexi_cap",
        "matchers": ["expense ratio"],
        "note": "fact lives under Overview, not a dedicated section",
    },
    {"query": "ELSS lock-in?", "scheme": "elss", "matchers": ["lock-in", "lockin"]},
    {"query": "Minimum SIP for mid cap", "scheme": "mid_cap", "matchers": ["min. for sip", "minimum sip"]},
    {
        "query": "How to download capital gains statement?",
        "scheme": "amc",
        "no_context": True,
        "note": "resolves to the AMC filter, then the Phase 8 section gate refuses "
        "because no page carries statement text",
    },
    {"query": "What's the weather today?", "no_context": True},
)


def _hit(retrieved: Retrieved, scheme: str | None, matchers: list[str], top_n: int = 3) -> bool:
    for chunk in retrieved.chunks[:top_n]:
        if scheme and chunk["scheme_id"] != scheme:
            continue
        haystack = f"{chunk['section']} {chunk['text']}".lower()
        if any(matcher.lower() in haystack for matcher in matchers):
            return True
    return False


def show(query: str, top_n: int | None = None) -> Retrieved:
    settings = get_settings()
    retrieved = retrieve(query, settings)
    top_n = top_n or settings.top_k

    print(f"\nQ: {query}")
    print(
        f"   scheme={resolve_scheme(query)!r}  section={detect_section(query)!r}  "
        f"filter={retrieved.scheme_filter!r}  no_context={retrieved.no_context}  "
        f"top_distance={retrieved.top_distance:.3f}"
    )
    for index, chunk in enumerate(retrieved.chunks[:top_n], start=1):
        print(
            f"   [{index}] d={chunk['distance']:.3f}  "
            f"{chunk['scheme_id']:<10} | {chunk['section']}"
        )
        print(f"       {chunk['text'][:120]}")
    return retrieved


def run_golden() -> int:
    cases = [json.loads(line) for line in GOLDEN_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    hits = 0
    print(f"{'id':<5} {'hit':<4} {'scheme':<10} query")
    print("-" * 78)
    for case in cases:
        retrieved = retrieve(case["query"])
        hit = _hit(retrieved, case.get("scheme"), case.get("matchers", []))
        hits += int(hit)
        got = retrieved.scheme_filter or "-"
        print(f"{case['id']:<5} {'PASS' if hit else 'MISS':<4} {got:<10} {case['query']}")
        if not hit and retrieved.chunks:
            best = retrieved.chunks[0]
            print(f"      best: {best['scheme_id']} | {best['section']} | d={best['distance']:.3f}")

    rate = hits / len(cases) if cases else 0.0
    print("-" * 78)
    print(f"hit@3: {hits}/{len(cases)} = {rate:.0%}  (target {TARGET_HIT_RATE:.0%})")
    return 0 if rate >= TARGET_HIT_RATE else 1


def _check_passed(check: dict, retrieved: Retrieved) -> bool:
    if check.get("no_context"):
        return retrieved.no_context and (
            check.get("scheme") is None
            or retrieved.scheme_filter == check.get("scheme")
        )
    if check.get("scheme_only"):
        return not retrieved.no_context and any(
            chunk["scheme_id"] == check.get("scheme") for chunk in retrieved.chunks[:3]
        )
    return not retrieved.no_context and _hit(
        retrieved, check.get("scheme"), check.get("matchers", [])
    )


def run_checks() -> int:
    failures = 0
    for check in DOD_CHECKS:
        retrieved = show(check["query"])
        passed = _check_passed(check, retrieved)
        failures += int(not passed)
        note = f"  ({check['note']})" if check.get("note") else ""
        print(f"   -> {'PASS' if passed else 'FAIL'}{note}")
    print(f"\nchecks: {len(DOD_CHECKS) - failures}/{len(DOD_CHECKS)} passed")
    return 0 if failures == 0 else 1


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Retrieval probe (no LLM calls).")
    parser.add_argument("query", nargs="*", help="Question to probe.")
    parser.add_argument("--golden", action="store_true", help="Run the 15 factual golden queries.")
    parser.add_argument("--checks", action="store_true", help="Run the Phase 4 DoD checks.")
    parser.add_argument("--k", type=int, default=None, help="How many chunks to print.")
    args = parser.parse_args(argv)

    if args.golden:
        return run_golden()
    if args.checks:
        return run_checks()
    if not args.query:
        parser.error("give a query, or use --golden / --checks")

    show(" ".join(args.query), args.k)
    return 0


if __name__ == "__main__":
    sys.exit(main())
