#!/bin/sh
# Serve the API from a Vercel container function.
#
# Vercel mounts the image read-only and provides a writable /tmp. Chroma
# (SQLite) and Hugging Face both write next to their caches, so the corpus and
# model baked into /opt at build time are copied into /tmp on every boot.
set -eu

DATA_SRC="${BAKED_DATA_DIR:-/opt/mf-data}"
CACHE_SRC="${BAKED_HF_CACHE_DIR:-/opt/hf-cache}"

if [ ! -f "$DATA_SRC/manifest.json" ] || [ ! -d "$DATA_SRC/chroma" ]; then
  echo "Baked corpus missing at $DATA_SRC; the image was not built correctly." >&2
  exit 1
fi

rm -rf /tmp/mf-data /tmp/hf-cache
cp -R "$DATA_SRC" /tmp/mf-data
cp -R "$CACHE_SRC" /tmp/hf-cache

# Offline mode keeps the model load local: the cache is complete in the image.
export HF_HOME=/tmp/hf-cache
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export RAW_DIR=/tmp/mf-data/raw
export MANIFEST_PATH=/tmp/mf-data/manifest.json
export CHROMA_PATH=/tmp/mf-data/chroma

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
