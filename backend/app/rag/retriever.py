"""Stage 4 — Retrieval.

Question -> (optional scheme filter, optional section boost) -> top-k chunks.

Two details matter on this corpus:

* Every document is embedded with a ``scheme_name — section.`` prefix, so the
  query is expanded with the resolved scheme's name before embedding. Without
  it, short queries like ``ELSS lock-in?`` sit at distance 0.67 (above the
  relevance gate); with it they land at ~0.19.
* Section keywords are matched against ``section + text``, not the Chroma
  ``section`` metadata field, because facts such as the expense ratio live under
  the ``Overview`` heading rather than a dedicated section.
* Two deterministic guards keep unsupported questions away from the generator:
  a query that names a fund outside the allowlist returns no context (a "small
  cap" query sits only 0.16 from the Mid Cap exit-load chunk), and a detected
  core section that no candidate chunk actually carries returns no context
  (the corpus has no statement text).

Nothing here calls an LLM, so it is safe to tune with ``eval/retrieval_probe.py``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from app.core.config import Settings, get_settings
from app.rag.corpus import BY_ID, CORPUS
from app.rag.embedder import embed_query
from app.rag.vectorstore import get_collection

# Words a query can use to ask about each of the 7 core question types.
SECTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "expense ratio": ("expense ratio", "expense", "ter", "total expense"),
    "exit load": ("exit load", "exit-load", "redemption charge"),
    "minimum sip": (
        "minimum sip",
        "min sip",
        "min. sip",
        "sip amount",
        "minimum investment",
        "min investment",
    ),
    "lock-in": ("lock-in", "lock in", "lockin", "lock in period"),
    "riskometer": ("riskometer", "risk level", "risk profile", "risk"),
    "benchmark": ("benchmark", "index"),
    "statement": ("statement", "capital gain", "capital gains", "account statement"),
}

# Substrings that prove a chunk actually carries the fact, used for the boost.
SECTION_TEXT_MATCHERS: dict[str, tuple[str, ...]] = {
    "expense ratio": ("expense ratio",),
    "exit load": ("exit load", "redemption"),
    "minimum sip": ("min. for sip", "minimum sip", "min. for 1st investment"),
    "lock-in": ("lock-in", "lockin"),
    "riskometer": ("very high risk", "riskometer", "risk level"),
    "benchmark": ("benchmark",),
    "statement": ("statement", "capital gain"),
}

# Question types that are answered at fund-house (AMC) level. "Download a
# statement" is not a per-scheme fact, so route it to the AMC page when the
# query names no scheme.
AMC_INTENT_SECTIONS = frozenset({"statement"})

# How much a section-matching chunk is promoted in the ranking (cosine distance).
SECTION_BONUS = 0.05

# --- Off-corpus scheme guard -------------------------------------------------
# The five allowed pages cover exactly five schemes. A question about any other
# fund must become "not in sources", never an answer borrowed from a neighbouring
# HDFC scheme: "HDFC Small Cap Fund" is only 0.16 away from Mid Cap's exit-load
# chunk, so the distance gate alone cannot catch it.
_FUND_NOUN_RE = re.compile(r"\b(?:funds?(?!\s+house)|etfs?|schemes?)\b", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_NAME_WINDOW = 4

# Tokens that describe the question, not the fund's name. Anything left inside
# the window before "fund"/"etf"/"scheme" is treated as part of a scheme name.
_GENERIC_NAME_TOKENS = frozenset(
    {
        "a", "about", "an", "and", "are", "can", "could", "did", "do", "does",
        "expense", "exit", "for", "fund", "funds", "give", "how", "i", "in",
        "invest", "investing", "investment", "is", "it", "its", "level", "load",
        "lock", "lockin", "many", "me", "min", "minimum", "much", "mutual",
        "my", "nav", "of", "on", "or", "our", "period", "plan", "plans",
        "please", "ratio", "return", "returns", "risk", "scheme", "schemes",
        "show", "sip", "statement", "tell", "that", "the", "these", "this",
        "those", "to", "was", "we", "were", "what", "which", "would", "you",
        "your", "etf", "etfs", "saver", "capital", "gains", "tax", "aum",
        "benchmark", "rate",
    }
)

# Other fund houses are outside the corpus even when the word "fund" is absent.
_OTHER_AMC_RE = re.compile(
    r"\b(?:icici|sbi|axis|kotak|nippon|aditya\s+birla|tata|dsp|franklin|"
    r"mirae|parag\s+parikh|quant|motilal|canara|idfc|bandhan|hsbc|invesco|"
    r"sundaram|union|baroda|navi|edelweiss|whiteoak|helios|zerodha)\b",
    re.IGNORECASE,
)

# HDFC questions that stay at AMC level are legitimate even without a scheme.
_AMC_TOPIC_RE = re.compile(
    r"\b(?:amc|fund\s+house|mutual\s+funds?|aum|assets\s+under\s+management|"
    r"incorporated|incorporation|how\s+many\s+(?:schemes|funds)|number\s+of\s+schemes|"
    r"how\s+to\s+invest)\b",
    re.IGNORECASE,
)

_PUNCT_RE = re.compile(r"[^\w\s-]")
_WS_RE = re.compile(r"\s+")
_AMC_EXPLICIT = ("amc", "fund house", "mutual fund")


@dataclass
class Retrieved:
    chunks: list[dict]
    top_distance: float
    scheme_filter: str | None
    section: str | None = None

    @property
    def no_context(self) -> bool:
        """True when the relevance gate fired or the store was empty."""
        return not self.chunks


def normalize(text: str) -> str:
    """Lowercase, strip punctuation (keeping hyphens), collapse whitespace."""
    return _WS_RE.sub(" ", _PUNCT_RE.sub(" ", text.lower())).strip()


def _has_uncovered_name(query: str) -> bool:
    """True when a fund noun is preceded by a word that names a scheme."""
    for match in _FUND_NOUN_RE.finditer(query):
        tokens = _TOKEN_RE.findall(query[: match.start()])
        window = [token.lower() for token in tokens[-_NAME_WINDOW:]]
        if any(token not in _GENERIC_NAME_TOKENS for token in window):
            return True
    return False


def mentions_uncovered_scheme(query: str) -> bool:
    """True when the query names a fund that the five-page corpus does not cover.

    Called only after ``resolve_scheme`` returned ``None``: a resolvable HDFC
    scheme is always allowed through. The check is deliberately conservative —
    generic wording ("a mutual fund", "the fund") does not trigger it.
    """
    text = query or ""
    if _OTHER_AMC_RE.search(text):
        return True

    tokens = set(normalize(text).split())
    if "hdfc" in tokens and not _AMC_TOPIC_RE.search(text):
        return True

    return _has_uncovered_name(text)


def resolve_scheme(query: str) -> str | None:
    """Return a scheme_id when one scheme wins clearly, else ``None``."""
    normalized = normalize(query)
    if not normalized:
        return None

    scored = sorted(
        (
            (
                max(fuzz.token_set_ratio(normalized, normalize(alias)) for alias in scheme.aliases),
                scheme.scheme_id,
            )
            for scheme in CORPUS
        ),
        reverse=True,
    )
    top_score, top_id = scored[0]
    second_score = scored[1][0]

    if top_score < 80:
        return None
    if top_score - second_score < 10:
        return None
    if top_id == "amc" and not any(token in normalized for token in _AMC_EXPLICIT):
        return None
    return top_id


def detect_section(query: str) -> str | None:
    """Return the canonical core-section key mentioned in the query, if any."""
    normalized = normalize(query)
    best: tuple[int, str] | None = None
    for section, keywords in SECTION_KEYWORDS.items():
        for keyword in keywords:
            needle = normalize(keyword)
            if not needle:
                continue
            pattern = rf"(?<!\w){re.escape(needle)}(?!\w)"
            if re.search(pattern, normalized):
                if best is None or len(needle) > best[0]:
                    best = (len(needle), section)
    return best[1] if best else None


def _section_matches(section: str, chunk: dict) -> bool:
    haystack = f"{chunk.get('section', '')} {chunk.get('text', '')}".lower()
    return any(matcher in haystack for matcher in SECTION_TEXT_MATCHERS.get(section, ()))


def _embed_input(query: str, scheme_id: str | None) -> str:
    """Mirror the document prefix so query and chunk vectors share context."""
    scheme = BY_ID.get(scheme_id) if scheme_id else None
    return f"{query} {scheme.scheme_name}" if scheme else query


def _fetch_candidates(query: str, scheme_id: str | None, limit: int) -> list[dict]:
    collection = get_collection()
    total = collection.count()
    if total == 0:
        return []

    where = {"scheme_id": scheme_id} if scheme_id else None
    result = collection.query(
        query_embeddings=[embed_query(_embed_input(query, scheme_id))],
        n_results=min(total, limit),
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    candidates: list[dict] = []
    for chunk_id, document, metadata, distance in zip(
        result["ids"][0],
        result["documents"][0],
        result["metadatas"][0],
        result["distances"][0],
    ):
        candidates.append(
            {
                "id": chunk_id,
                "text": document,
                **metadata,
                "distance": float(distance),
            }
        )
    return candidates


def retrieve(query: str, settings: Settings | None = None) -> Retrieved:
    """Return the top-k chunks for ``query`` or an empty result (no_context)."""
    settings = settings or get_settings()
    scheme = resolve_scheme(query)
    section = detect_section(query)

    if scheme is None and mentions_uncovered_scheme(query):
        return Retrieved(chunks=[], top_distance=1.0, scheme_filter=None, section=section)

    if scheme is None and section in AMC_INTENT_SECTIONS:
        scheme = "amc"

    candidates = _fetch_candidates(query, scheme, max(settings.top_k * 4, settings.top_k))
    if not candidates:
        return Retrieved(chunks=[], top_distance=1.0, scheme_filter=scheme, section=section)

    nearest = candidates[0]
    if nearest["distance"] > settings.similarity_threshold:
        return Retrieved(
            chunks=[],
            top_distance=nearest["distance"],
            scheme_filter=scheme,
            section=section,
        )

    matched = (
        sorted(
            (chunk for chunk in candidates if _section_matches(section, chunk)),
            key=lambda chunk: chunk["distance"],
        )[: settings.section_boost_k]
        if section
        else []
    )

    # A core-section question whose fact type appears in no candidate chunk is
    # unsupported. This is how the missing statement/capital-gains text becomes
    # a deterministic refusal instead of a guess from adjacent chunks.
    if section and not matched:
        return Retrieved(
            chunks=[],
            top_distance=nearest["distance"],
            scheme_filter=scheme,
            section=section,
        )

    boosted_ids = {chunk["id"] for chunk in matched}

    def rank_score(chunk: dict) -> float:
        return chunk["distance"] - (SECTION_BONUS if chunk["id"] in boosted_ids else 0.0)

    def sort_key(chunk: dict) -> tuple[float, int, float]:
        return (rank_score(chunk), 0 if chunk["id"] in boosted_ids else 1, chunk["distance"])

    ranked = sorted(candidates, key=sort_key)
    selected = ranked[: settings.top_k]

    # Never let the bonus hide the globally closest chunk.
    if nearest["id"] not in {chunk["id"] for chunk in selected}:
        selected = [nearest, *selected[: settings.top_k - 1]]

    # Order by boosted score so a section-matching chunk for a core question
    # surfaces in the top-3; raw distance is still reported for the gate.
    selected.sort(key=sort_key)
    return Retrieved(
        chunks=selected,
        top_distance=nearest["distance"],
        scheme_filter=scheme,
        section=section,
    )
