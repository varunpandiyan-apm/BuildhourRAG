# syntax=docker/dockerfile:1

# Phase 9 — backend image.
# The embedding model is baked in at build time so the first request is warm;
# corpus data lives on a volume (/data) and is built on first boot if absent.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf-cache \
    RAW_DIR=/data/raw \
    MANIFEST_PATH=/data/manifest.json \
    CHROMA_PATH=/data/chroma

WORKDIR /app

# curl is only for the container health check; gosu drops privileges after the
# entrypoint fixes ownership of a freshly mounted /data volume.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl gosu \
    && rm -rf /var/lib/apt/lists/*

# torch==2.15.0+cpu comes from the PyTorch CPU index, not PyPI. The extra
# index keeps every other dependency on PyPI.
COPY requirements.txt ./
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu \
    -r requirements.txt

ARG EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
ENV EMBEDDING_MODEL=${EMBEDDING_MODEL}
RUN python -c "import os; from sentence_transformers import SentenceTransformer; SentenceTransformer(os.environ['EMBEDDING_MODEL'])" \
    && chmod -R a+rX /opt/hf-cache

COPY app ./app
COPY scripts ./scripts
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

RUN chmod +x /usr/local/bin/docker-entrypoint.sh \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /data /opt/hf-cache

# Starts as root only to fix volume ownership, then drops to appuser (gosu).
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

ENTRYPOINT ["docker-entrypoint.sh"]
