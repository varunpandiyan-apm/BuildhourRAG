from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Every value can be overridden via environment/.env."""

    # LLM
    groq_api_key: str = ""
    groq_model: str = "qwen/qwen3.8-27b"
    groq_temperature: float = 0.1
    groq_max_tokens: int = 350

    # Embeddings
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    # Storage
    raw_dir: str = "./data/raw"
    manifest_path: str = "./data/manifest.json"
    chroma_path: str = "./data/chroma"
    chroma_collection: str = "mf_faq_chunks"

    # Retrieval
    top_k: int = 6
    section_boost_k: int = 3
    similarity_threshold: float = 0.55

    # Chunking
    chunk_size: int = 700
    chunk_overlap: int = 120
    min_chunk: int = 120

    # API
    cors_origins: list[str] = ["http://localhost:3000"]
    rate_limit_per_min: int = 10
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
