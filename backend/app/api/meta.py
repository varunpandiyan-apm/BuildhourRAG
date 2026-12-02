import logging

from fastapi import APIRouter

from app.core.config import get_settings
from app.rag.corpus import CORPUS
from app.rag.manifest import last_updated, read_manifest

logger = logging.getLogger(__name__)

router = APIRouter(tags=["meta"])


@router.get("/health")
def health() -> dict:
    """Liveness probe with live Chroma count, embedder and LLM state."""
    manifest = read_manifest()
    llm_configured = bool(get_settings().groq_api_key)
    try:
        from app.rag.embedder import is_loaded
        from app.rag.vectorstore import count

        chunks = count()
        embedding_loaded = is_loaded()
    except Exception:  # noqa: BLE001 — health must never raise
        logger.exception("Health check: vector store unavailable")
        return {
            "status": "degraded",
            "chunks": 0,
            "embedding_model_loaded": False,
            "llm_configured": llm_configured,
            "last_ingest_at": manifest.get("last_ingest_at"),
        }

    return {
        "status": "ok" if manifest.get("pages") else "degraded",
        "chunks": chunks,
        "embedding_model_loaded": embedding_loaded,
        "llm_configured": llm_configured,
        "last_ingest_at": manifest.get("last_ingest_at"),
    }


@router.get("/meta")
def meta() -> dict:
    """Corpus metadata sourced from data/manifest.json."""
    settings = get_settings()
    manifest = read_manifest()
    return {
        "last_updated": last_updated(),
        "last_ingest_at": manifest.get("last_ingest_at"),
        "chunking": manifest.get("chunking"),
        "chunks": manifest.get("chunks"),
        "vector_store": manifest.get("vector_store"),
        "embedding_model": settings.embedding_model,
        "corpus": [
            {
                "scheme_id": page.get("scheme_id"),
                "scheme_name": page.get("scheme_name"),
                "url": page.get("url"),
                "status": page.get("status"),
                "sections": page.get("sections"),
                "fetched_at": page.get("fetched_at"),
            }
            for page in manifest.get("pages", [])
        ],
    }


@router.get("/schemes")
def schemes() -> dict:
    """The 5 allowlisted schemes (single source of truth: corpus.py)."""
    return {
        "schemes": [
            {
                "scheme_id": scheme.scheme_id,
                "scheme_name": scheme.scheme_name,
                "url": scheme.url,
            }
            for scheme in CORPUS
        ]
    }
