"""Corpus allowlist invariants — the PRD's hard boundary."""

from app.rag.corpus import ALLOWED_URLS, BY_ID, CORPUS


def test_exactly_five_schemes():
    assert len(CORPUS) == 5
    assert len(ALLOWED_URLS) == 5


def test_all_urls_are_groww_mutual_fund_pages():
    assert all(url.startswith("https://groww.in/mutual-funds/") for url in ALLOWED_URLS)


def test_flexi_cap_slug_alias_and_title_guard():
    flexi = BY_ID["flexi_cap"]
    assert "hdfc-equity-fund" in flexi.url
    assert "hdfc equity fund" in flexi.aliases
    assert flexi.title_must_contain == "Flexi Cap"


def test_aliases_are_lowercase():
    for scheme in CORPUS:
        assert scheme.aliases
        assert all(alias == alias.lower() for alias in scheme.aliases)
