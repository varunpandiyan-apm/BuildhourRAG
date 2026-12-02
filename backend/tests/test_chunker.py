"""Stage 2 chunker tests — offline, plus a real-corpus check when data exists."""

from pathlib import Path

import pytest

from app.core.config import get_settings
from app.rag.chunker import (
    Chunk,
    chunk_page,
    chunk_pages,
    compute_stats,
    split_recursive,
    validate_chunks,
)
from app.rag.loader import read_raw_pages

SETTINGS = get_settings()
RAW_DIR = Path(SETTINGS.raw_dir)


def _raw(sections: list[tuple[str, str]]) -> dict:
    return {
        "scheme_id": "flexi_cap",
        "scheme_name": "HDFC Flexi Cap Fund - Direct Plan Growth",
        "page_title": "HDFC Flexi Cap Direct Plan Growth",
        "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
        "fetched_at": "2026-12-01T10:00:00+05:30",
        "sections": [{"heading": h, "text": t} for h, t in sections],
    }


def test_split_recursive_short_text_is_untouched():
    assert split_recursive("Exit load of 1% within 1 year", 700, 120) == [
        "Exit load of 1% within 1 year"
    ]


def test_split_recursive_respects_size_and_keeps_everything():
    text = " ".join(f"Fact number {i} about the scheme." for i in range(120))
    parts = split_recursive(text, 700, 120)
    assert len(parts) > 1
    assert all(part.strip() for part in parts)
    assert all(len(part) <= 700 + 120 for part in parts)
    # no fact is lost across the split
    for i in range(120):
        assert f"Fact number {i} " in " ".join(parts)


def test_split_recursive_rejects_bad_overlap():
    with pytest.raises(ValueError):
        split_recursive("abc", 10, 10)


def test_short_section_emits_single_chunk_with_label():
    raw = _raw([("Exit Load", "Exit load of 1% if redeemed within 1 year")])
    chunks = chunk_page(raw, SETTINGS)
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.id == "flexi_cap::exit-load::0"
    assert chunk.text == "Exit load of 1% if redeemed within 1 year"
    assert chunk.embed_text.startswith(
        "HDFC Flexi Cap Fund - Direct Plan Growth — Exit Load. "
    )
    assert chunk.chunk_index == 0


def test_long_section_splits_into_indexed_chunks():
    long_text = " ".join(f"Sentence {i} about fund management." for i in range(300))
    chunks = chunk_page(_raw([("Fund management", long_text)]), SETTINGS)
    assert len(chunks) > 1
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert all(c.section == "Fund management" for c in chunks)
    assert len({c.id for c in chunks}) == len(chunks)
    assert all(len(c.text) <= 1000 for c in chunks)


def test_chunk_has_all_ten_fields():
    chunk = chunk_page(_raw([("Overview", "Expense ratio 0.74%")]), SETTINGS)[0]
    assert isinstance(chunk, Chunk)
    assert len(chunk.to_dict()) == 10
    assert set(chunk.metadata()) == {
        "scheme_id",
        "scheme_name",
        "section",
        "source_url",
        "page_title",
        "fetched_at",
        "chunk_index",
    }


def test_chunk_pages_disambiguates_duplicate_headings():
    raw = _raw([("Overview", "Expense ratio 0.74%")])
    duplicate = dict(raw, sections=raw["sections"] * 2)
    chunks = chunk_pages([duplicate], SETTINGS)
    assert len(chunks) == 2
    assert len({chunk.id for chunk in chunks}) == 2


def test_stats_counts_schemes_and_core_sections():
    raw = _raw(
        [
            ("Overview", "Expense ratio 0.74% Min. for SIP 100 Very High Risk"),
            ("Exit Load", "Exit load of 1% if redeemed within 1 year"),
            ("Investment Objective", "Fund benchmark NIFTY 500"),
        ]
    )
    chunks = chunk_pages([raw], SETTINGS)
    stats = compute_stats(chunks, SETTINGS)
    assert stats["total"] == 3
    assert stats["by_scheme"] == {"flexi_cap": 3}
    assert stats["core_sections"]["expense ratio"] == 1
    assert stats["core_sections"]["exit load"] == 1
    assert stats["core_sections"]["benchmark"] == 1
    assert "lock-in" in stats["missing_required_core"]
    assert stats["params"]["chunk_size"] == SETTINGS.chunk_size


@pytest.mark.skipif(not RAW_DIR.exists(), reason="raw corpus not loaded")
def test_real_corpus_meets_phase2_gates():
    raw_pages = read_raw_pages()
    chunks = chunk_pages(raw_pages, SETTINGS)
    stats = compute_stats(chunks, SETTINGS)

    assert 40 <= stats["total"] <= 120
    assert stats["max_chars"] <= 1000
    assert stats["empty"] == 0
    assert set(stats["by_scheme"]) == {raw["scheme_id"] for raw in raw_pages}
    assert validate_chunks(chunks, stats) == []
    assert stats["missing_optional_core"] == ["statements"]
