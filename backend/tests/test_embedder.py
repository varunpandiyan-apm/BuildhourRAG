"""Stage 3 embedder tests (loads the real MiniLM model once)."""

import pytest

from app.rag import embedder

pytestmark = pytest.mark.slow


def test_embedding_dimension_is_384_and_normalised():
    vectors = embedder.embed_texts(["exit load", "expense ratio of HDFC ELSS"])
    assert len(vectors) == 2
    assert len(vectors[0]) == 384
    assert embedder.dimension() == 384
    assert embedder.is_loaded()
    for vector in vectors:
        norm = sum(value * value for value in vector) ** 0.5
        assert abs(norm - 1.0) < 1e-5


def test_embed_query_matches_embed_texts():
    query = "What is the exit load for HDFC Flexi Cap?"
    assert embedder.embed_query(query) == embedder.embed_texts([query])[0]
