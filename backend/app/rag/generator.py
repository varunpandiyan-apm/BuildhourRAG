"""Phase 5 generator — Groq JSON completion, retries, JSON repair.

The model is grounded in retrieved context only. This module never sees or logs
anything but the question it is asked to answer; callers own request logging.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import TYPE_CHECKING, Any

from app.core.config import Settings, get_settings
from app.rag.prompts import (
    SYSTEM_PROMPT,
    build_user_prompt,
    fallback_citation,
    not_in_sources_response,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.rag.retriever import Retrieved

logger = logging.getLogger(__name__)

ALLOWED_INTENTS = frozenset({"factual", "advice", "performance", "out_of_scope", "not_in_sources"})
RETRYABLE_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504})
MAX_ATTEMPTS = 3
JSON_REPAIR_INSTRUCTION = "Return valid JSON only."

_client: Any = None

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


class GenerationError(RuntimeError):
    """Raised when the LLM cannot be reached or returns unusable output."""


def get_client() -> Any:
    """Return the process-wide Groq client, creating it on first use."""
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.groq_api_key:
            raise GenerationError("GROQ_API_KEY is not configured")
        from groq import Groq

        _client = Groq(api_key=settings.groq_api_key)
    return _client


def reset_client() -> None:
    """Drop the cached client (tests only)."""
    global _client
    _client = None


def _is_retryable(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    if status in RETRYABLE_STATUS:
        return True
    name = type(exc).__name__
    return name in {
        "APITimeoutError",
        "APIConnectionError",
        "RateLimitError",
        "InternalServerError",
        "TimeoutError",
        "ConnectionError",
    }


def _complete(client: Any, messages: list[dict], settings: Settings) -> str:
    response = client.chat.completions.create(
        model=settings.groq_model,
        temperature=settings.groq_temperature,
        max_tokens=settings.groq_max_tokens,
        response_format={"type": "json_object"},
        messages=messages,
    )
    content = response.choices[0].message.content
    return content or ""


def _call_with_retry(client: Any, messages: list[dict], settings: Settings) -> str:
    """Call Groq, retrying timeout/5xx twice with 1 s, then 2 s backoff."""
    for attempt in range(MAX_ATTEMPTS):
        try:
            return _complete(client, messages, settings)
        except Exception as exc:  # noqa: BLE001 - classified below
            if attempt == MAX_ATTEMPTS - 1 or not _is_retryable(exc):
                raise
            time.sleep(2**attempt)
    raise GenerationError("unreachable")


def parse_json(content: str) -> dict:
    """Parse model JSON, tolerating code fences and surrounding prose."""
    text = (content or "").strip()
    if not text:
        raise ValueError("empty completion")

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
        raise ValueError("completion is not a JSON object")
    except json.JSONDecodeError:
        pass

    fenced = _FENCE_RE.search(text)
    if fenced:
        try:
            parsed = json.loads(fenced.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    raise ValueError("no JSON object in completion")


def _normalize(result: Any, retrieved: "Retrieved") -> dict:
    data = dict(result) if isinstance(result, dict) else {}
    url, label = fallback_citation(retrieved)

    intent = str(data.get("intent") or "").strip().lower()
    if intent not in ALLOWED_INTENTS:
        intent = "factual"

    answer = str(data.get("answer") or "").strip()
    answered = bool(data.get("answered_from_sources", intent == "factual"))

    if intent == "factual" and (not answer or not answered):
        # Never surface an ungrounded factual answer.
        return not_in_sources_response(retrieved)
    if not answer:
        return not_in_sources_response(retrieved)

    return {
        "intent": intent,
        "answer": answer,
        "citation_url": str(data.get("citation_url") or url),
        "citation_label": str(data.get("citation_label") or label),
        "answered_from_sources": answered and intent == "factual",
    }


def generate(
    question: str,
    retrieved: "Retrieved",
    settings: Settings | None = None,
) -> dict:
    """Return ``{intent, answer, citation_url, citation_label, answered_from_sources}``."""
    settings = settings or get_settings()
    if not retrieved.chunks:
        return not_in_sources_response(retrieved)

    client = get_client()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(question, retrieved.chunks)},
    ]

    try:
        content = _call_with_retry(client, messages, settings)
        try:
            parsed = parse_json(content)
        except ValueError:
            repair_messages = [*messages, {"role": "user", "content": JSON_REPAIR_INSTRUCTION}]
            content = _call_with_retry(client, repair_messages, settings)
            parsed = parse_json(content)
    except ValueError as exc:
        logger.warning("Generation returned unusable JSON: %s", exc)
        return not_in_sources_response(retrieved)
    except GenerationError:
        raise
    except Exception as exc:  # noqa: BLE001 - surface a typed error to the API
        raise GenerationError(f"Generation failed: {type(exc).__name__}") from exc

    return _normalize(parsed, retrieved)
