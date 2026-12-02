"""Stage 3 — Embeddings.

Loads ``all-MiniLM-L6-v2`` once per process and reuses it for both ingestion
and (from Phase 4) query embedding. Vectors are always L2-normalised so the
Chroma collection can use cosine space.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from app.core.config import get_settings

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

if TYPE_CHECKING:  # pragma: no cover - typing only
    from sentence_transformers import SentenceTransformer

_model: "SentenceTransformer | None" = None
_dimension: int | None = None


def get_model() -> "SentenceTransformer":
    """Return the process-wide embedding model, loading it on first use."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(get_settings().embedding_model)
    return _model


def is_loaded() -> bool:
    return _model is not None


def dimension() -> int:
    global _dimension
    if _dimension is None:
        model = get_model()
        getter = getattr(model, "get_embedding_dimension", None) or getattr(
            model, "get_sentence_embedding_dimension"
        )
        _dimension = int(getter())
    return _dimension


def embed_texts(texts: list[str], batch_size: int = 32) -> list[list[float]]:
    if not texts:
        return []
    vectors = get_model().encode(
        texts,
        normalize_embeddings=True,
        batch_size=batch_size,
        show_progress_bar=False,
    )
    return vectors.tolist()


def embed_query(text: str) -> list[float]:
    return embed_texts([text])[0]
