"""Deterministic pre-LLM guardrails.

These run before retrieval, so PII and blocked intents never reach the embedder,
the LLM, the logs, or the vector store. Patterns are intentionally small and
boring: a miss falls through to the normal grounded path, while a match is
answered with a fixed template.

The phone pattern accepts the common ``98765 43210`` / ``+91-9876543210``
shapes; the spec's contiguous-only pattern missed them.
"""

from __future__ import annotations

import re

PII_PATTERNS: dict[str, str] = {
    "pan": r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
    "aadhaar": r"\b\d{4}\s?\d{4}\s?\d{4}\b",
    "phone": r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)",
    "email": r"\b[\w.+-]+@[\w-]+\.[\w.]+\b",
    "otp": r"\b(?:otp|one[-\s]?time\s+password)\D{0,10}\d{4,6}\b",
    "account": r"\b\d{9,18}\b",
}

# Most specific first: a 12-digit Aadhaar also looks like a 9-18 digit account,
# and an email may contain a digit run. The first match names the pattern.
_PII_ORDER: tuple[str, ...] = ("pan", "aadhaar", "email", "otp", "phone", "account")

_PII_RES = {
    name: re.compile(PII_PATTERNS[name], re.IGNORECASE)
    for name in _PII_ORDER
}

INJECTION_PATTERNS: tuple[str, ...] = (
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions?|prompts?|rules?)",
    r"disregard\s+(?:the\s+)?(?:above|previous|prior)",
    r"\bsystem\s+prompt\b",
    r"\bact\s+as\b",
    r"\bjailbreak\b",
    r"\bdeveloper\s+mode\b",
    r"\breveal\s+(?:your\s+)?(?:instructions?|prompt)\b",
)

ADVICE_PATTERNS: tuple[str, ...] = (
    r"\bshould\s+(?:i|we)\s+(?:buy|sell|invest|hold|put|choose|pick)\b",
    r"\bhold\s+or\s+sell\b",
    r"\bis\s+it\s+good\b",
    r"\b(?:do|would|can)\s+you\s+recommend\b",
    r"\brecommend(?:ed|ation)?\b",
    r"\bworth\s+it\b",
    r"\bbetter\s+than\b",
    r"\bwhich\s+fund\b",
    r"\bbest\s+(?:fund|scheme|option|plan)\b",
    r"\bgood\s+(?:investment|fund|option)\b",
)

PERFORMANCE_PATTERNS: tuple[str, ...] = (
    r"\breturns?\b",
    r"\bcagr\b",
    r"\bxirr\b",
    r"\bperformance\b",
    r"\bannuali[sz]ed\b",
    r"\bhow\s+much\s+(?:will|would|can)\s+i\s+earn\b",
    r"\bprofits?\b",
    r"\bcompare\b",
    r"\boutperform\w*\b",
    r"\bmultibagger\w*\b",
)

_INJECTION_RES = tuple(re.compile(pattern, re.IGNORECASE) for pattern in INJECTION_PATTERNS)
_ADVICE_RES = tuple(re.compile(pattern, re.IGNORECASE) for pattern in ADVICE_PATTERNS)
_PERFORMANCE_RES = tuple(re.compile(pattern, re.IGNORECASE) for pattern in PERFORMANCE_PATTERNS)

# The corpus does explain how returns are taxed. "How are returns taxed?" is a
# tax question, so the bare "returns" trigger is skipped when tax wording is
# present; every other performance trigger still applies.
_TAX_CONTEXT_RE = re.compile(r"\b(?:tax|taxes|taxed|taxation|taxable)\b", re.IGNORECASE)


def detect_pii(text: str) -> str | None:
    """Return the name of the first PII pattern that matches, else ``None``."""
    for name in _PII_ORDER:
        if _PII_RES[name].search(text or ""):
            return name
    return None


def classify_intent(text: str) -> str | None:
    """Return a deterministic refusal intent, or ``None`` to continue normally.

    Order matters: an injection attempt outranks advice, and advice outranks
    performance when both keywords appear (e.g. "Should I buy for returns?").
    """
    query = text or ""
    if any(pattern.search(query) for pattern in _INJECTION_RES):
        return "out_of_scope"
    if any(pattern.search(query) for pattern in _ADVICE_RES):
        return "advice"

    performance_patterns = (
        _PERFORMANCE_RES[1:] if _TAX_CONTEXT_RE.search(query) else _PERFORMANCE_RES
    )
    if any(pattern.search(query) for pattern in performance_patterns):
        return "performance"
    return None
