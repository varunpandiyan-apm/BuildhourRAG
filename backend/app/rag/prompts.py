"""Phase 5 prompt templates and citation helpers.

The refusal text deliberately contains no raw URL: the link travels in the
response's ``citation`` field so the answer body stays URL-free.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.rag.corpus import AMC_URL, BY_ID

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.rag.retriever import Retrieved

SYSTEM_PROMPT = """\
You are a facts-only mutual fund FAQ assistant for Groww pages about HDFC Mutual Fund.

RULES
1. Answer ONLY using the CONTEXT below. Never use outside knowledge.
2. Answer in at most 3 sentences. No bullet lists. No markdown. No URLs in the answer text.
3. If CONTEXT does not contain the answer, set intent="not_in_sources",
   answered_from_sources=false, and say the information is not available on the
   provided page. Never guess.
4. Never give investment advice, recommendations, or opinions about buying, selling,
   or holding. Never compute or compare returns. If asked, set intent="advice" or
   "performance" and politely refuse.
5. Never ask for or mention PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.
6. Return JSON only, matching the schema.

SCHEMA
{"intent": "factual|advice|performance|out_of_scope|not_in_sources",
 "answer": "string",
 "citation_url": "string (one of the CONTEXT URLs)",
 "citation_label": "string",
 "answered_from_sources": true|false}
"""

USER_TEMPLATE = """\
QUESTION: {question}

CONTEXT
{context_blocks}
"""

CONTEXT_BLOCK = "[{i}] ({scheme_name} — {section})\n{text}\nSOURCE: {source_url}\n"

NOT_IN_SOURCES_ANSWER = "That detail isn't available on the official pages I cover."

# Rendered server-side and never sent through the model. The link travels in
# the response's citation field, so the answer body stays URL-free (P5 rule).
REFUSALS: dict[str, str] = {
    "advice": (
        "I can only share facts from the official HDFC Mutual Fund pages, "
        "not investment advice. The linked scheme page has the details."
    ),
    "performance": (
        "I don't compute or compare returns. The linked scheme page has the "
        "official performance figures."
    ),
    "not_in_sources": NOT_IN_SOURCES_ANSWER,
    "pii": (
        "Please don't share personal or account information. "
        "I only answer general scheme questions."
    ),
    "out_of_scope": (
        "I can only answer factual questions about the HDFC Mutual Fund "
        "pages covered here."
    ),
}

PII_INTENT = "out_of_scope"


def build_context_blocks(chunks: list[dict]) -> str:
    return "\n".join(
        CONTEXT_BLOCK.format(
            i=index,
            scheme_name=chunk.get("scheme_name", ""),
            section=chunk.get("section", ""),
            text=chunk.get("text", ""),
            source_url=chunk.get("source_url", ""),
        )
        for index, chunk in enumerate(chunks, start=1)
    )


def build_user_prompt(question: str, chunks: list[dict]) -> str:
    return USER_TEMPLATE.format(question=question, context_blocks=build_context_blocks(chunks))


def default_label(chunk: dict) -> str:
    return f"{chunk.get('scheme_name', 'HDFC Mutual Fund')} — {chunk.get('section', 'Overview')}"


def fallback_citation(retrieved: "Retrieved") -> tuple[str, str]:
    """A citation that is always allowlisted, even when retrieval is empty."""
    chunks = getattr(retrieved, "chunks", None) or []
    if chunks:
        return chunks[0].get("source_url", AMC_URL), default_label(chunks[0])

    scheme_id = getattr(retrieved, "scheme_filter", None)
    scheme = BY_ID.get(scheme_id) if scheme_id else None
    if scheme is not None:
        return scheme.url, f"{scheme.scheme_name} — Scheme page"
    return AMC_URL, "HDFC Mutual Fund — AMC overview"


def not_in_sources_response(retrieved: "Retrieved") -> dict:
    url, label = fallback_citation(retrieved)
    return {
        "intent": "not_in_sources",
        "answer": NOT_IN_SOURCES_ANSWER,
        "citation_url": url,
        "citation_label": label,
        "answered_from_sources": False,
    }


def refusal_response(
    template: str,
    url: str | None = None,
    label: str | None = None,
    intent: str | None = None,
) -> dict:
    """Build a fixed refusal; ``template='pii'`` returns no citation."""
    if template not in REFUSALS:
        raise KeyError(f"unknown refusal template: {template}")

    return {
        "intent": intent or template,
        "answer": REFUSALS[template],
        "citation_url": url,
        "citation_label": label if url else None,
        "answered_from_sources": False,
    }
