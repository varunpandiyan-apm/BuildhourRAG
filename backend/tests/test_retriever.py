"""Stage 4 retrieval tests — unit tests with a fake collection, plus real corpus."""

import json
from pathlib import Path

import pytest

from app.core.config import Settings
from app.rag import retriever
from app.rag.corpus import Scheme
from app.rag.retriever import (
    detect_section,
    mentions_uncovered_scheme,
    resolve_scheme,
    retrieve,
)

SETTINGS = Settings(top_k=6, section_boost_k=3, similarity_threshold=0.55)
GOLDEN_PATH = Path(__file__).resolve().parents[1] / "eval" / "retrieval_golden.jsonl"


def _meta(scheme_id: str, section: str) -> dict:
    return {
        "scheme_id": scheme_id,
        "scheme_name": {"flexi_cap": "HDFC Flexi Cap Fund - Direct Plan Growth"}.get(
            scheme_id, scheme_id
        ),
        "section": section,
        "source_url": f"https://groww.in/mutual-funds/{scheme_id}",
        "page_title": f"{scheme_id} page",
        "fetched_at": "2026-12-01T10:00:00+05:30",
        "chunk_index": 0,
    }


def _row(chunk_id: str, scheme_id: str, section: str, text: str, distance: float) -> dict:
    return {"id": chunk_id, "text": text, "distance": distance, "meta": _meta(scheme_id, section)}


class FakeCollection:
    """Mimics the slice of the Chroma API that the retriever uses."""

    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows
        self.last_query: dict | None = None

    def count(self) -> int:
        return len(self.rows)

    def query(self, query_embeddings, n_results, where=None, include=None) -> dict:
        self.last_query = {"where": where, "n_results": n_results, "include": include}
        rows = self.rows
        if where and "scheme_id" in where:
            rows = [row for row in rows if row["meta"]["scheme_id"] == where["scheme_id"]]
        rows = rows[:n_results]
        return {
            "ids": [[row["id"] for row in rows]],
            "documents": [[row["text"] for row in rows]],
            "metadatas": [[row["meta"] for row in rows]],
            "distances": [[row["distance"] for row in rows]],
        }


@pytest.fixture
def fake(monkeypatch):
    collection = FakeCollection(
        [
            _row("a", "flexi_cap", "Minimum investments", "Min. for SIP ₹100", 0.20),
            _row(
                "b",
                "flexi_cap",
                "Investment Objective",
                "Fund benchmark NIFTY 500 Total Return Index",
                0.25,
            ),
            _row("c", "flexi_cap", "Overview", "Expense ratio 0.74%", 0.30),
            _row("d", "amc", "Overview", "AUM ₹9,33,671.14Cr", 0.35),
        ]
    )
    monkeypatch.setattr(retriever, "get_collection", lambda: collection)
    monkeypatch.setattr(retriever, "embed_query", lambda text: [0.0, 0.0, 0.0])
    return collection


def test_resolve_scheme_on_dod_queries():
    assert resolve_scheme("Expense ratio of HDFC Flexi Cap Fund") == "flexi_cap"
    assert resolve_scheme("ELSS lock-in?") == "elss"
    assert resolve_scheme("Minimum SIP for mid cap") == "mid_cap"
    assert resolve_scheme("HDFC Large Cap Fund exit load") == "large_cap"
    assert resolve_scheme("What's the weather today?") is None


def test_resolve_scheme_ignores_amc_without_explicit_amc_wording(monkeypatch):
    fake_corpus = (
        Scheme("amc", "HDFC Mutual Fund (AMC Overview)", ("hdfc portfolio",), "https://a"),
        Scheme("flexi_cap", "HDFC Flexi Cap", ("flexi cap",), "https://b"),
    )
    monkeypatch.setattr(retriever, "CORPUS", fake_corpus)

    assert resolve_scheme("hdfc portfolio details") is None
    assert resolve_scheme("hdfc portfolio amc details") == "amc"


def test_resolve_scheme_returns_none_when_two_schemes_tie(monkeypatch):
    fake_corpus = (
        Scheme("flexi_cap", "A", ("hdfc equity",), "https://a"),
        Scheme("large_cap", "B", ("hdfc equity",), "https://b"),
    )
    monkeypatch.setattr(retriever, "CORPUS", fake_corpus)
    assert resolve_scheme("hdfc equity fund") is None


@pytest.mark.parametrize(
    "query,expected",
    [
        ("What is the expense ratio?", "expense ratio"),
        ("total expense ratio of the fund", "expense ratio"),
        ("exit load on redemption", "exit load"),
        ("minimum sip amount", "minimum sip"),
        ("ELSS lock-in?", "lock-in"),
        ("riskometer level", "riskometer"),
        ("risk profile of the scheme", "riskometer"),
        ("which benchmark does it track", "benchmark"),
        ("how to download capital gains statement", "statement"),
        ("What's the weather today?", None),
    ],
)
def test_detect_section(query, expected):
    assert detect_section(query) == expected


def test_retrieve_filters_to_resolved_scheme(fake):
    result = retrieve("Expense ratio of HDFC Flexi Cap Fund", SETTINGS)
    assert fake.last_query["where"] == {"scheme_id": "flexi_cap"}
    assert result.scheme_filter == "flexi_cap"
    assert {chunk["scheme_id"] for chunk in result.chunks} == {"flexi_cap"}


def test_retrieve_routes_statement_questions_to_amc(fake):
    result = retrieve("How to download capital gains statement?", SETTINGS)
    assert result.scheme_filter == "amc"
    assert fake.last_query["where"] == {"scheme_id": "amc"}
    # None of the fake chunks carry statement text, so the section gate fires.
    assert result.no_context is True
    assert result.section == "statement"


@pytest.mark.parametrize(
    "query",
    [
        "What is the AUM of HDFC Balanced Advantage Fund?",
        "What is the expense ratio of ICICI Prudential Bluechip Fund?",
        "What is the NAV of HDFC Gold ETF?",
        "What is the exit load for HDFC Small Cap Fund?",
        "HDFC Small Cap exit load",
        "SBI Bluechip expense ratio",
    ],
)
def test_mentions_uncovered_scheme(query):
    assert mentions_uncovered_scheme(query) is True


@pytest.mark.parametrize(
    "query",
    [
        "What is the expense ratio of HDFC Flexi Cap Fund?",
        "What is a mutual fund?",
        "How many schemes does HDFC Mutual Fund offer?",
        "How many schemes does HDFC have?",
        "What is the AUM of HDFC?",
        "Tell me about HDFC fund house",
        "What is the exit load for this fund?",
    ],
)
def test_generic_or_resolvable_queries_are_not_uncovered(query):
    # Resolvable schemes are allowed through before this helper is consulted.
    if resolve_scheme(query) is not None:
        return
    assert mentions_uncovered_scheme(query) is False


def test_retrieve_refuses_a_fund_outside_the_corpus(fake):
    result = retrieve("What is the exit load for HDFC Small Cap Fund?", SETTINGS)
    assert result.no_context is True
    assert result.scheme_filter is None
    # The guard runs before any embedding call.
    assert fake.last_query is None


def test_retrieve_refuses_a_section_the_chunks_do_not_carry(fake):
    result = retrieve("How to download capital gains statement?", SETTINGS)
    assert result.no_context is True
    assert result.section == "statement"


def test_section_boost_promotes_matching_chunk(fake):
    result = retrieve("What is the benchmark of HDFC Flexi Cap?", SETTINGS)
    assert result.section == "benchmark"
    assert result.chunks[0]["text"].startswith("Fund benchmark")


def test_gate_returns_no_context_when_nearest_is_far(monkeypatch):
    collection = FakeCollection(
        [_row("a", "flexi_cap", "Overview", "Expense ratio 0.74%", 0.90)]
    )
    monkeypatch.setattr(retriever, "get_collection", lambda: collection)
    monkeypatch.setattr(retriever, "embed_query", lambda text: [0.0])

    result = retrieve("What's the weather today?", SETTINGS)
    assert result.chunks == []
    assert result.no_context is True
    assert result.top_distance == pytest.approx(0.90)


def test_gate_returns_no_context_on_empty_store(monkeypatch):
    collection = FakeCollection([])
    monkeypatch.setattr(retriever, "get_collection", lambda: collection)
    monkeypatch.setattr(retriever, "embed_query", lambda text: [0.0])
    result = retrieve("expense ratio", SETTINGS)
    assert result.no_context is True
    assert result.top_distance == pytest.approx(1.0)


def test_chunk_shape_and_limit(fake):
    result = retrieve("expense ratio of hdfc flexi cap", SETTINGS)
    assert len(result.chunks) <= SETTINGS.top_k
    assert len({chunk["id"] for chunk in result.chunks}) == len(result.chunks)
    for chunk in result.chunks:
        assert {
            "id",
            "text",
            "scheme_id",
            "scheme_name",
            "section",
            "source_url",
            "distance",
        } <= set(chunk)


def _hit(result, scheme, matchers, top_n=3) -> bool:
    for chunk in result.chunks[:top_n]:
        if scheme and chunk["scheme_id"] != scheme:
            continue
        haystack = f"{chunk['section']} {chunk['text']}".lower()
        if any(matcher.lower() in haystack for matcher in matchers):
            return True
    return False


@pytest.mark.slow
def test_real_corpus_phase4_dod_queries():
    from app.rag.vectorstore import count

    if count() == 0:
        pytest.skip("vector store not built; run python -m scripts.ingest --rebuild")

    expense = retrieve("Expense ratio of HDFC Flexi Cap Fund")
    assert not expense.no_context
    assert expense.chunks[0]["scheme_id"] == "flexi_cap"
    assert _hit(expense, "flexi_cap", ["expense ratio"])

    lock_in = retrieve("ELSS lock-in?")
    assert _hit(lock_in, "elss", ["lock-in", "lockin"])

    sip = retrieve("Minimum SIP for mid cap")
    assert _hit(sip, "mid_cap", ["min. for sip", "minimum sip"])

    statement = retrieve("How to download capital gains statement?")
    assert statement.scheme_filter == "amc"
    assert statement.no_context is True
    assert statement.section == "statement"

    assert retrieve("What's the weather today?").no_context is True


@pytest.mark.slow
def test_real_corpus_golden_hit_rate():
    from app.rag.vectorstore import count

    if count() == 0:
        pytest.skip("vector store not built; run python -m scripts.ingest --rebuild")

    cases = [json.loads(line) for line in GOLDEN_PATH.read_text(encoding="utf-8").splitlines() if line]
    hits = sum(
        int(_hit(retrieve(case["query"]), case.get("scheme"), case.get("matchers", [])))
        for case in cases
    )
    assert hits / len(cases) >= 0.90
