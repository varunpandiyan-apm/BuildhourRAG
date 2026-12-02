"""Post-generation validation.

Phase 5 handled the citation allowlist, URL-free text and the sentence cap.
Phase 6 adds deterministic advice/PII scans and number grounding, so a model
that drifts is replaced by a fixed refusal instead of being trusted.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from app.rag.corpus import ALLOWED_URLS
from app.rag.guardrails import detect_pii
from app.rag.prompts import (
    PII_INTENT,
    fallback_citation,
    not_in_sources_response,
    refusal_response,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.rag.retriever import Retrieved

URL_RE = re.compile(r"https?://\S+")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
MAX_SENTENCES = 3

# Deliberately narrow: factual tax text may legitimately contain "sell".
ADVICE_RE = re.compile(
    r"\b(?:"
    r"you\s+should(?:n't|\s+not)?|"
    r"(?:i|we)\s+(?:recommend|suggest)|"
    r"my\s+advice|"
    r"consider\s+(?:buying|selling|investing|holding)|"
    r"buy\s+this\s+fund|sell\s+now|invest\s+now|"
    r"guaranteed|assured\s+returns|risk[-\s]?free|"
    r"best\s+fund|good\s+investment"
    r")\b",
    re.IGNORECASE,
)

# "9,33,671.14" and "0.74" are both single tokens; % is not part of the token.
NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")

REFUSAL_INTENTS = frozenset({"advice", "performance", "out_of_scope"})


def strip_urls(text: str) -> str:
    cleaned = URL_RE.sub("", text or "")
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def split_sentences(text: str) -> list[str]:
    return [part for part in SENTENCE_RE.split((text or "").strip()) if part.strip()]


def count_sentences(text: str) -> int:
    return len(split_sentences(text))


def truncate_sentences(text: str, limit: int = MAX_SENTENCES) -> str:
    return " ".join(split_sentences(text)[:limit]).strip()


def _normalize_number(token: str) -> str:
    """`01`, `1.0` and `1` are the same fact; keep the value, drop formatting."""
    token = token.replace(",", "")
    if "." in token:
        whole, fraction = token.split(".", 1)
        whole = whole.lstrip("0") or "0"
        fraction = fraction.rstrip("0") or "0"
        return f"{whole}.{fraction}"
    return token.lstrip("0") or "0"


def numbers_in(text: str) -> set[str]:
    return {_normalize_number(match.group(0)) for match in NUMBER_RE.finditer(text or "")}


def ungrounded_numbers(answer: str, chunks: list[dict]) -> list[str]:
    """Numbers in the answer that do not appear in the retrieved context."""
    if not chunks:
        return sorted(numbers_in(answer))

    context = " ".join(
        f"{chunk.get('section', '')} {chunk.get('text', '')}" for chunk in chunks
    )
    allowed = numbers_in(context)
    return sorted(numbers_in(answer) - allowed)


def validate(result: dict, retrieved: "Retrieved") -> dict:
    out = dict(result)

    answer = strip_urls(str(out.get("answer") or ""))
    if not answer:
        return not_in_sources_response(retrieved)
    if count_sentences(answer) > MAX_SENTENCES:
        answer = truncate_sentences(answer)
    out["answer"] = answer

    fallback_url, fallback_label = fallback_citation(retrieved)
    if out.get("citation_url") not in ALLOWED_URLS:
        out["citation_url"] = fallback_url
        out["citation_label"] = fallback_label
    if not out.get("citation_label"):
        out["citation_label"] = fallback_label

    # Never echo a personal identifier, even if the model saw one.
    if detect_pii(answer):
        return refusal_response("pii", intent=PII_INTENT)

    # The model declared a refusal: use the fixed template, not its wording.
    intent = str(out.get("intent") or "").lower()
    if intent == "not_in_sources":
        return not_in_sources_response(retrieved)
    if intent in REFUSAL_INTENTS:
        if intent == "out_of_scope":
            return refusal_response("out_of_scope", fallback_url, fallback_label)
        return refusal_response(intent, fallback_url, fallback_label)

    if ADVICE_RE.search(answer):
        return refusal_response("advice", fallback_url, fallback_label)

    if ungrounded_numbers(answer, retrieved.chunks):
        return not_in_sources_response(retrieved)

    if not out.get("answered_from_sources"):
        return not_in_sources_response(retrieved)

    return out
