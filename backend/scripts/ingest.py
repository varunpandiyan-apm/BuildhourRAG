"""Ingestion CLI.

Full run = load -> chunk -> embed -> upsert -> manifest.

    python -m scripts.ingest              # full pipeline
    python -m scripts.ingest --load-only  # Stage 1 only
    python -m scripts.ingest --chunk-only # Stage 2 only, from disk (no network)
    python -m scripts.ingest --rebuild    # reset Chroma + reload everything
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.rag import vectorstore
from app.rag.chunker import chunk_pages, compute_stats, format_stats, validate_chunks
from app.rag.embedder import dimension, embed_texts
from app.rag.loader import load_corpus, read_raw_pages
from app.rag.manifest import read_manifest, write_manifest


def _print_results(pages: list[dict]) -> None:
    for page in pages:
        scheme_id = page.get("scheme_id", "?")
        status = page.get("status", "?")
        if status == "ok":
            flag = "ok" if page.get("changed", True) else "unchanged"
            print(
                f"[load] {scheme_id:<10} {flag:<9} "
                f"{page.get('sections', 0):>3} sections  "
                f"{page.get('chars', 0):>7,} chars"
            )
        else:
            print(f"[load] {scheme_id:<10} FAILED    {page.get('error', 'unknown error')}")


def _pages_meta(raw_pages: list[dict]) -> list[dict]:
    """Manifest page records for a chunk-only run."""
    manifest_pages = read_manifest().get("pages", [])
    if manifest_pages:
        return manifest_pages
    return [
        {
            "scheme_id": raw["scheme_id"],
            "scheme_name": raw.get("scheme_name"),
            "url": raw.get("url"),
            "status": "ok",
            "fetched_at": raw.get("fetched_at"),
            "sections": len(raw.get("sections", [])),
        }
        for raw in raw_pages
    ]


def _run_chunking(pages: list[dict], raw_pages: list[dict]):
    settings = get_settings()
    chunks = chunk_pages(raw_pages, settings)
    stats = compute_stats(chunks, settings)
    print(format_stats(stats))

    failures = validate_chunks(chunks, stats)
    for failure in failures:
        print(f"[chunk] GATE FAILED: {failure}")
    return chunks, stats, failures


def _run_embedding(chunks, rebuild: bool):
    settings = get_settings()
    failures: list[str] = []

    if rebuild:
        vectorstore.reset()
        print(f"[store] reset collection '{settings.chroma_collection}'")

    started = time.perf_counter()
    embeddings = embed_texts([chunk.embed_text for chunk in chunks])
    embed_seconds = time.perf_counter() - started
    dims = len(embeddings[0]) if embeddings else dimension()
    print(f"[embed] {len(embeddings)} vectors ({dims}d) in {embed_seconds:.1f}s")

    started = time.perf_counter()
    written = vectorstore.upsert_chunks(chunks, embeddings=embeddings)
    store_seconds = time.perf_counter() - started
    stored = vectorstore.count()
    print(
        f"[store] upserted {written} → collection '{settings.chroma_collection}' "
        f"({stored} stored) in {store_seconds:.1f}s"
    )

    if stored != len(chunks):
        failures.append(f"Chroma count {stored} != chunk count {len(chunks)}")

    report = {
        "collection": settings.chroma_collection,
        "count": stored,
        "dimension": dims,
        "embedded": written,
        "embedded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "embed_seconds": round(embed_seconds, 1),
    }
    return report, failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest the HDFC Mutual Fund corpus.")
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Reset the vector store, then force a full reload and re-embed.",
    )
    parser.add_argument(
        "--load-only",
        action="store_true",
        help="Stop after Stage 1 (Loading).",
    )
    parser.add_argument(
        "--chunk-only",
        action="store_true",
        help="Stop after Stage 2 (Chunking); no embeddings.",
    )
    args = parser.parse_args(argv)

    if args.load_only and args.chunk_only:
        parser.error("--load-only and --chunk-only are mutually exclusive")

    settings = get_settings()
    configure_logging(settings.log_level)
    for noisy in (
        "httpx",
        "httpx2",
        "urllib3",
        "chromadb",
        "filelock",
        "huggingface_hub",
        "sentence_transformers",
    ):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    if args.chunk_only:
        print("[load] using raw pages from disk (no network)")
        raw_all = read_raw_pages()
        pages = _pages_meta(raw_all)
        ok_ids = {page.get("scheme_id") for page in pages if page.get("status") == "ok"}
        raw_pages = [raw for raw in raw_all if raw["scheme_id"] in ok_ids] if ok_ids else raw_all
    else:
        print("[load] fetching 5 allowlisted Groww pages (no link-following)")
        pages = load_corpus(force=args.rebuild)
        _print_results(pages)

        failed = [page for page in pages if page.get("status") != "ok"]
        print(f"\n[load] {len(pages) - len(failed)}/{len(pages)} pages ok")

        if args.load_only:
            write_manifest(pages, mode="load")
            print(f"[manifest] {settings.manifest_path} written")
            print("[done] Stage 1 complete")
            return 1 if failed else 0

        ok_ids = {page.get("scheme_id") for page in pages if page.get("status") == "ok"}
        raw_pages = [raw for raw in read_raw_pages() if raw["scheme_id"] in ok_ids]

    chunks, stats, failures = _run_chunking(pages, raw_pages)

    if args.chunk_only:
        existing_store = read_manifest().get("vector_store") or {}
        store_count = existing_store.get("count")
        if store_count is not None and store_count != stats["total"]:
            print(
                f"[store] NOTE: vector store holds {store_count} chunks but there are now "
                f"{stats['total']}; run a full ingest to re-embed"
            )
        write_manifest(pages, mode="chunk", chunks=stats)
        print(f"[manifest] {settings.manifest_path} updated (chunk params + stats)")
        print("[done] Stage 2 complete")
        return 1 if failures else 0

    report, embed_failures = _run_embedding(chunks, rebuild=args.rebuild)
    failures.extend(embed_failures)
    for failure in failures:
        print(f"[store] GATE FAILED: {failure}")

    write_manifest(pages, mode="load+chunk+embed", chunks=stats, vector_store=report)
    print(f"[manifest] {settings.manifest_path} updated (chunks + vector store)")
    print("[done] Pipeline complete")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
