"""Stage 3 — Chroma vector store wrapper.

One persistent collection, cosine space. ``upsert`` is keyed by chunk id, so
re-running ingestion is idempotent.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import get_settings
from app.rag.embedder import embed_texts

if TYPE_CHECKING:  # pragma: no cover - typing only
    from chromadb.api.models.Collection import Collection

    from app.rag.chunker import Chunk

_client: "chromadb.ClientAPI | None" = None


def get_client() -> "chromadb.ClientAPI":
    global _client
    if _client is None:
        settings = get_settings()
        _client = chromadb.PersistentClient(
            path=settings.chroma_path,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
    return _client


def get_collection() -> "Collection":
    settings = get_settings()
    return get_client().get_or_create_collection(
        name=settings.chroma_collection,
        metadata={"hnsw:space": "cosine"},
    )


def upsert_chunks(
    chunks: list["Chunk"],
    embeddings: list[list[float]] | None = None,
    batch_size: int = 100,
) -> int:
    """Upsert chunks in batches. Returns the number written.

    Pass ``embeddings`` when the caller already embedded the chunks (the CLI
    does this once so it can report timing/dimension).
    """
    if not chunks:
        return 0
    if embeddings is not None and len(embeddings) != len(chunks):
        raise ValueError("embeddings length must match chunks length")

    collection = get_collection()
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        if embeddings is None:
            batch_embeddings = embed_texts([chunk.embed_text for chunk in batch])
        else:
            batch_embeddings = embeddings[start : start + batch_size]
        collection.upsert(
            ids=[chunk.id for chunk in batch],
            documents=[chunk.text for chunk in batch],
            embeddings=batch_embeddings,
            metadatas=[chunk.metadata() for chunk in batch],
        )
    return len(chunks)


def count() -> int:
    return get_collection().count()


def reset() -> None:
    """Delete and recreate the collection (used by --rebuild)."""
    settings = get_settings()
    client = get_client()
    try:
        client.delete_collection(name=settings.chroma_collection)
    except Exception:  # noqa: BLE001 — a missing collection is fine
        pass
    get_collection()


def reset_client() -> None:
    """Drop the cached client (tests only)."""
    global _client
    _client = None
