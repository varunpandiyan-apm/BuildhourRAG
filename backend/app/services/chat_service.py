"""Turn orchestration: guardrails -> retrieve -> generate -> validate -> assemble."""

from __future__ import annotations

import logging
import re
import time
import uuid
from typing import Any

from app.core.config import Settings, get_settings
from app.models.schemas import ChatMessage, ChatResponse, Citation
from app.rag.corpus import AMC_URL, BY_ID
from app.rag.generator import generate
from app.rag.guardrails import classify_intent, detect_pii
from app.rag.manifest import last_updated
from app.rag.prompts import PII_INTENT, refusal_response
from app.rag.retriever import AMC_INTENT_SECTIONS, detect_section, resolve_scheme, retrieve
from app.rag.validator import validate

logger = logging.getLogger(__name__)

LAST_UPDATED_PREFIX = "Last updated from sources:"

# "its expense ratio" after "expense ratio of HDFC Flexi Cap Fund?" needs the
# scheme from the previous user turn. Deliberately narrow: only explicit
# pronouns trigger carry-over, so a new topic is never filtered to the old fund.
PRONOUN_RE = re.compile(r"\b(?:its|it|this fund|that fund|the fund|same fund)\b", re.IGNORECASE)
HISTORY_TURNS = 8


def new_request_id() -> str:
    return f"req_{uuid.uuid4().hex[:12]}"


def build_retrieval_query(message: str, history: list[ChatMessage] | None = None) -> str:
    """Expand a pronoun follow-up with the scheme named in the last user turn."""
    if (
        not history
        or resolve_scheme(message)
        or not PRONOUN_RE.search(message)
        or detect_section(message) in AMC_INTENT_SECTIONS
    ):
        return message

    for turn in reversed(history[-HISTORY_TURNS:]):
        if turn.role != "user":
            continue
        scheme_id = resolve_scheme(turn.content)
        if scheme_id and scheme_id in BY_ID:
            # Mirrors the retriever's own query expansion (query + scheme name).
            return f"{message} {BY_ID[scheme_id].scheme_name}"
    return message


def citation_for_query(message: str) -> tuple[str, str]:
    """A deterministic allowlisted link for a refusal, before retrieval runs."""
    scheme_id = resolve_scheme(message)
    scheme = BY_ID.get(scheme_id) if scheme_id else None
    if scheme is not None:
        return scheme.url, f"{scheme.scheme_name} — Scheme page"
    return AMC_URL, "HDFC Mutual Fund — AMC overview"


def apply_guardrails(message: str, request_id: str) -> dict[str, Any] | None:
    """Short-circuit PII and blocked intents. Logs names, never message text."""
    pii = detect_pii(message)
    if pii:
        logger.info(
            "chat guardrail request_id=%s guardrail=pii:%s intent=%s",
            request_id,
            pii,
            PII_INTENT,
        )
        return refusal_response("pii", intent=PII_INTENT)

    intent = classify_intent(message)
    if intent:
        url, label = citation_for_query(message)
        logger.info(
            "chat guardrail request_id=%s guardrail=%s intent=%s",
            request_id,
            intent,
            intent,
        )
        return refusal_response(intent, url, label)
    return None


def with_last_updated(answer: str, date: str) -> str:
    answer = (answer or "").strip()
    if LAST_UPDATED_PREFIX.lower() in answer.lower():
        return answer
    return f"{answer}\n\n{LAST_UPDATED_PREFIX} {date}".strip()


def assemble(result: dict, date: str, request_id: str) -> ChatResponse:
    citation = None
    if result.get("citation_url"):
        citation = Citation(
            url=result["citation_url"],
            label=result.get("citation_label") or "",
        )

    return ChatResponse(
        intent=str(result.get("intent") or "not_in_sources"),
        answer=with_last_updated(result.get("answer", ""), date),
        citation=citation,
        last_updated=date,
        answered_from_sources=bool(result.get("answered_from_sources")),
        request_id=request_id,
    )


def handle_turn(
    message: str,
    history: list[ChatMessage] | None = None,
    request_id: str | None = None,
    settings: Settings | None = None,
) -> ChatResponse:
    """Run one chat turn. Never logs the user's message text."""
    settings = settings or get_settings()
    request_id = request_id or new_request_id()
    date = last_updated() or "unknown"

    shortcut = apply_guardrails(message, request_id)
    if shortcut is not None:
        return assemble(shortcut, date, request_id)

    query = build_retrieval_query(message, history)

    started = time.perf_counter()
    retrieved = retrieve(query, settings)
    retrieve_ms = (time.perf_counter() - started) * 1000

    started = time.perf_counter()
    result = generate(message, retrieved, settings)
    generate_ms = (time.perf_counter() - started) * 1000

    result = validate(result, retrieved)

    logger.info(
        "chat request_id=%s intent=%s chunks=%d top_distance=%.3f "
        "scheme=%s retrieve_ms=%.0f generate_ms=%.0f history=%d",
        request_id,
        result.get("intent"),
        len(retrieved.chunks),
        retrieved.top_distance,
        retrieved.scheme_filter or "-",
        retrieve_ms,
        generate_ms,
        len(history or []),
    )

    return assemble(result, date, request_id)
