#!/bin/sh
# Build the knowledge base on first boot, then serve the API.
# RUN_INGEST=auto   -> ingest when the manifest or Chroma dir is missing (default)
# RUN_INGEST=always -> rebuild every start (fresh Groww data)
# RUN_INGEST=never  -> never ingest (exit 1 if either artifact is missing)
set -eu

MANIFEST="${MANIFEST_PATH:-/data/manifest.json}"
CHROMA="${CHROMA_PATH:-/data/chroma}"
MODE="${RUN_INGEST:-auto}"

case "$MODE" in
  auto|always|never) ;;
  *)
    echo "Invalid RUN_INGEST='$MODE' (expected auto, always, or never)." >&2
    exit 2
    ;;
esac

# A fresh bind/network volume may be root-owned. Fix it once, then drop to the
# unprivileged app user for ingest and serving.
if [ "$(id -u)" = "0" ]; then
  DATA_DIR="$(dirname "$MANIFEST")"
  mkdir -p "$DATA_DIR" "$CHROMA"
  chown -R appuser:appuser "$DATA_DIR" "$CHROMA"
  exec gosu appuser "$0" "$@"
fi

if [ "$MODE" = "always" ]; then
  echo "RUN_INGEST=always: rebuilding the corpus..."
  python -m scripts.ingest --rebuild
elif [ "$MODE" = "auto" ] && { [ ! -f "$MANIFEST" ] || [ ! -d "$CHROMA" ]; }; then
  echo "Corpus incomplete (manifest=$MANIFEST, chroma=$CHROMA); building it (this downloads the 5 pages)..."
  python -m scripts.ingest --rebuild
elif [ ! -f "$MANIFEST" ] || [ ! -d "$CHROMA" ]; then
  echo "RUN_INGEST=$MODE but the corpus is incomplete (manifest=$MANIFEST, chroma=$CHROMA); refusing to start." >&2
  exit 1
else
  echo "Using existing corpus at $MANIFEST (RUN_INGEST=$MODE)."
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
