"""Stage 2 — Chunking.

Section-aware first, recursive character split as fallback. Each chunk keeps
its section label so retrieval can filter/boost on it, and carries an
``embed_text`` prefix (scheme + section) that disambiguates near-identical
sentences across the 5 schemes.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from app.core.config import Settings

# Sections at or below this length are emitted as a single chunk (spec: 900).
WHOLE_SECTION_LIMIT = 900
MAX_CHUNK_CHARS = 1000
SEPARATORS = ("\n\n", "\n", ". ", " ")

# The 7 core question types from the PRD, mapped to tolerant text matchers.
# "riskometer" facts appear as "Very High Risk" on Groww; "statements" is not
# present on any of the 5 pages (tracked as a corpus gap, not a chunker bug).
CORE_SECTIONS: dict[str, tuple[str, ...]] = {
    "expense ratio": ("expense ratio",),
    "exit load": ("exit load",),
    "minimum sip": ("min. for sip", "minimum sip"),
    "lock-in": ("lock-in",),
    "riskometer": ("riskometer", "very high risk"),
    "benchmark": ("benchmark",),
    "statements": ("statement",),
}
REQUIRED_CORE = (
    "expense ratio",
    "exit load",
    "minimum sip",
    "lock-in",
    "riskometer",
    "benchmark",
)

_WS_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    embed_text: str
    scheme_id: str
    scheme_name: str
    section: str
    source_url: str
    page_title: str
    fetched_at: str
    chunk_index: int

    def to_dict(self) -> dict:
        return asdict(self)

    def metadata(self) -> dict:
        """Chroma metadata (id/text/embed_text are stored separately)."""
        return {
            "scheme_id": self.scheme_id,
            "scheme_name": self.scheme_name,
            "section": self.section,
            "source_url": self.source_url,
            "page_title": self.page_title,
            "fetched_at": self.fetched_at,
            "chunk_index": self.chunk_index,
        }


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "section"


def normalize_ws(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


def split_recursive(text: str, size: int, overlap: int) -> list[str]:
    """Split on ['\\n\\n', '\\n', '. ', ' '], then merge to ``size`` with overlap."""
    if size <= 0:
        raise ValueError("size must be positive")
    if not 0 <= overlap < size:
        raise ValueError("overlap must be >= 0 and < size")

    text = text.strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]

    pieces = _recursive_split(text, SEPARATORS, size)
    chunks = _merge_pieces(pieces, size, overlap)
    return [chunk for chunk in (part.strip() for part in chunks) if chunk]


def _recursive_split(text: str, separators: tuple[str, ...], size: int) -> list[str]:
    if len(text) <= size:
        return [text]

    for position, separator in enumerate(separators):
        if not separator or separator not in text:
            continue
        parts = text.split(separator)
        # Re-attach the separator so concatenation reconstructs the original.
        parts = [part + separator for part in parts[:-1]] + [parts[-1]]

        pieces: list[str] = []
        for part in parts:
            if not part.strip():
                continue
            if len(part) <= size:
                pieces.append(part)
            else:
                pieces.extend(_recursive_split(part, separators[position + 1 :], size))
        if pieces:
            return pieces

    # No separator left: hard split on characters.
    return [text[i : i + size] for i in range(0, len(text), size)]


def _merge_pieces(pieces: list[str], size: int, overlap: int) -> list[str]:
    chunks: list[str] = []
    current = ""

    for piece in pieces:
        if not piece.strip():
            continue
        if not current:
            current = piece.lstrip()
        elif len(current) + len(piece) <= size:
            current += piece
        else:
            chunks.append(current)
            tail = _overlap_tail(current, overlap)
            current = f"{tail}{piece}".strip()

    if current.strip():
        chunks.append(current)
    return chunks


def _overlap_tail(text: str, overlap: int) -> str:
    if overlap <= 0:
        return ""
    tail = text[-overlap:]
    space = tail.find(" ")
    if space != -1 and space + 1 < len(tail):
        tail = tail[space + 1 :]
    return tail


def _merge_short(parts: list[str], min_chars: int) -> list[str]:
    """Merge split fragments shorter than ``min_chars`` into a neighbour."""
    merged: list[str] = []
    for part in parts:
        if not part:
            continue
        if merged and len(part) < min_chars:
            merged[-1] = f"{merged[-1]} {part}".strip()
        else:
            merged.append(part)

    if len(merged) > 1 and len(merged[0]) < min_chars:
        merged[1] = f"{merged[0]} {merged[1]}".strip()
        merged.pop(0)
    return merged


def chunk_page(raw: dict, settings: Settings) -> list[Chunk]:
    scheme_id = raw["scheme_id"]
    scheme_name = raw.get("scheme_name") or raw.get("page_title") or scheme_id
    page_title = raw.get("page_title", "")
    source_url = raw.get("url", "")
    fetched_at = raw.get("fetched_at", "")

    chunks: list[Chunk] = []
    used_ids: set[str] = set()

    for section in raw.get("sections", []):
        heading = normalize_ws(section.get("heading", "")) or "Overview"
        text = normalize_ws(section.get("text", ""))
        if not text:
            continue

        if len(text) <= WHOLE_SECTION_LIMIT:
            parts = [text]
        else:
            parts = _merge_short(
                split_recursive(text, settings.chunk_size, settings.chunk_overlap),
                settings.min_chunk,
            )

        base_id = f"{scheme_id}::{slugify(heading)}"
        for index, part in enumerate(parts):
            chunk_id = f"{base_id}::{index}"
            if chunk_id in used_ids:
                chunk_id = f"{base_id}::{index}::{len(used_ids)}"
            used_ids.add(chunk_id)

            chunks.append(
                Chunk(
                    id=chunk_id,
                    text=part,
                    embed_text=f"{scheme_name} — {heading}. {part}",
                    scheme_id=scheme_id,
                    scheme_name=scheme_name,
                    section=heading,
                    source_url=source_url,
                    page_title=page_title,
                    fetched_at=fetched_at,
                    chunk_index=index,
                )
            )

    return chunks


def chunk_pages(raw_pages: list[dict], settings: Settings) -> list[Chunk]:
    chunks: list[Chunk] = []
    for raw in raw_pages:
        chunks.extend(chunk_page(raw, settings))

    ids = [chunk.id for chunk in chunks]
    if len(ids) != len(set(ids)):
        duplicates = sorted({chunk_id for chunk_id in ids if ids.count(chunk_id) > 1})
        raise AssertionError(f"duplicate chunk ids: {duplicates[:5]}")
    return chunks


def compute_stats(chunks: list[Chunk], settings: Settings) -> dict:
    lengths = [len(chunk.text) for chunk in chunks]
    by_scheme: dict[str, int] = {}
    for chunk in chunks:
        by_scheme[chunk.scheme_id] = by_scheme.get(chunk.scheme_id, 0) + 1

    core_hits: dict[str, int] = {}
    for name, matchers in CORE_SECTIONS.items():
        core_hits[name] = sum(
            1
            for chunk in chunks
            if any(f"{chunk.section} {chunk.text}".lower().find(m) != -1 for m in matchers)
        )

    return {
        "total": len(chunks),
        "min_chars": min(lengths) if lengths else 0,
        "max_chars": max(lengths) if lengths else 0,
        "mean_chars": round(sum(lengths) / len(lengths)) if lengths else 0,
        "empty": sum(1 for length in lengths if length == 0),
        "by_scheme": by_scheme,
        "core_sections": core_hits,
        "missing_required_core": [name for name in REQUIRED_CORE if core_hits[name] == 0],
        "missing_optional_core": [
            name for name in CORE_SECTIONS if name not in REQUIRED_CORE and core_hits[name] == 0
        ],
        "params": {
            "strategy": "section-aware+recursive",
            "chunk_size": settings.chunk_size,
            "overlap": settings.chunk_overlap,
            "min_chunk": settings.min_chunk,
            "whole_section_limit": WHOLE_SECTION_LIMIT,
        },
    }


def validate_chunks(chunks: list[Chunk], stats: dict) -> list[str]:
    """Sanity gates from Implementation.md §2.2."""
    failures: list[str] = []
    if not 20 <= stats["total"] <= 250:
        failures.append(f"chunk count {stats['total']} outside 20–250")
    if stats["max_chars"] > MAX_CHUNK_CHARS:
        failures.append(f"max chunk {stats['max_chars']} > {MAX_CHUNK_CHARS} chars")
    if stats["empty"]:
        failures.append(f"{stats['empty']} empty chunks")
    if stats["missing_required_core"]:
        failures.append(f"missing core sections: {', '.join(stats['missing_required_core'])}")
    if len({chunk.id for chunk in chunks}) != len(chunks):
        failures.append("duplicate chunk ids")
    return failures


def format_stats(stats: dict) -> str:
    scheme_bits = " ".join(f"{key}={value}" for key, value in stats["by_scheme"].items())
    core_bits = " ".join(f"{key}={value}" for key, value in stats["core_sections"].items())
    lines = [
        f"[chunk] total={stats['total']}  min={stats['min_chars']}  "
        f"max={stats['max_chars']}  mean={stats['mean_chars']}",
        f"[chunk] by scheme: {scheme_bits}",
        f"[chunk] sections: {core_bits}",
    ]
    if stats["missing_required_core"]:
        lines.append(f"[chunk] MISSING core: {', '.join(stats['missing_required_core'])}")
    if stats["missing_optional_core"]:
        lines.append(f"[chunk] not in sources: {', '.join(stats['missing_optional_core'])}")
    return "\n".join(lines)
