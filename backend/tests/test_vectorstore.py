"""Stage 3 vector store tests — temporary Chroma dir, fake 3-d embeddings."""

import pytest

from app.core.config import Settings
from app.rag import vectorstore
from app.rag.chunker import Chunk

DIM = 3


def _chunk(index: int) -> Chunk:
    return Chunk(
        id=f"flexi_cap::section::item{index}",
        text=f"Fact number {index}",
        embed_text=f"HDFC Flexi Cap — Section. Fact number {index}",
        scheme_id="flexi_cap",
        scheme_name="HDFC Flexi Cap",
        section="Section",
        source_url="https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
        page_title="HDFC Flexi Cap Direct Plan Growth",
        fetched_at="2026-12-01T10:00:00+05:30",
        chunk_index=index,
    )


@pytest.fixture
def store(tmp_path, monkeypatch):
    settings = Settings(
        chroma_path=str(tmp_path / "chroma"),
        chroma_collection="test_chunks",
    )
    monkeypatch.setattr(vectorstore, "get_settings", lambda: settings)
    monkeypatch.setattr(
        vectorstore,
        "embed_texts",
        lambda texts: [[0.1, 0.2, 0.3] for _ in texts],
    )
    vectorstore.reset_client()
    yield settings
    vectorstore.reset_client()


def test_upsert_is_idempotent_and_persists_metadata(store):
    chunks = [_chunk(i) for i in range(5)]
    assert vectorstore.upsert_chunks(chunks) == 5
    assert vectorstore.count() == 5

    # Re-upserting the same ids must not duplicate.
    assert vectorstore.upsert_chunks(chunks) == 5
    assert vectorstore.count() == 5

    result = vectorstore.get_collection().get(ids=[chunks[0].id])
    metadata = result["metadatas"][0]
    assert metadata["scheme_id"] == "flexi_cap"
    assert metadata["section"] == "Section"
    assert metadata["chunk_index"] == 0
    assert result["documents"][0] == "Fact number 0"


def test_upsert_accepts_precomputed_embeddings(store):
    chunks = [_chunk(i) for i in range(3)]
    embeddings = [[0.0, 0.0, 1.0] for _ in chunks]
    vectorstore.upsert_chunks(chunks, embeddings=embeddings)
    assert vectorstore.count() == 3


def test_upsert_rejects_embedding_length_mismatch(store):
    chunks = [_chunk(0), _chunk(1)]
    with pytest.raises(ValueError, match="length must match"):
        vectorstore.upsert_chunks(chunks, embeddings=[[0.1, 0.2, 0.3]])


def test_reset_empties_collection(store):
    vectorstore.upsert_chunks([_chunk(0)])
    assert vectorstore.count() == 1
    vectorstore.reset()
    assert vectorstore.count() == 0


def test_embedding_dimension_matches_collection_vectors(store):
    chunks = [_chunk(0)]
    vectorstore.upsert_chunks(chunks)
    result = vectorstore.get_collection().get(ids=[chunks[0].id], include=["embeddings"])
    assert len(result["embeddings"][0]) == DIM
