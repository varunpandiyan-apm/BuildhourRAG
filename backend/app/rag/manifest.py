"""Typed manifest helpers. The manifest drives "Last updated from sources"."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from app.core.config import get_settings


def manifest_path() -> Path:
    return Path(get_settings().manifest_path)


def read_manifest() -> dict:
    path = manifest_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def write_manifest(
    pages: list[dict],
    mode: str,
    chunks: dict | None = None,
    vector_store: dict | None = None,
) -> dict:
    settings = get_settings()
    existing = read_manifest()
    manifest = {
        "last_ingest_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "run": {"mode": mode, "pages": len(pages)},
        "chunking": {
            "strategy": "section-aware+recursive",
            "chunk_size": settings.chunk_size,
            "overlap": settings.chunk_overlap,
            "min_chunk": settings.min_chunk,
        },
        "embedding_model": settings.embedding_model,
        "pages": pages,
    }

    # Keep earlier stage reports when a later run stops before them.
    if chunks is None:
        chunks = existing.get("chunks")
    if vector_store is None:
        vector_store = existing.get("vector_store")
    if chunks is not None:
        manifest["chunks"] = chunks
    if vector_store is not None:
        manifest["vector_store"] = vector_store

    path = manifest_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def last_updated() -> str | None:
    """Oldest successful fetch date across pages, e.g. '01 Dec 2026'."""
    manifest = read_manifest()
    dates: list[datetime] = []
    for page in manifest.get("pages", []):
        if page.get("status") != "ok" or not page.get("fetched_at"):
            continue
        try:
            dates.append(datetime.fromisoformat(page["fetched_at"]))
        except ValueError:
            continue

    if not dates:
        return None
    return min(dates).strftime("%d %b %Y")
