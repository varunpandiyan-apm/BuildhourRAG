"""Phase 5 generator tests — fake Groq client, no network."""

from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.rag import generator
from app.rag.generator import GenerationError, generate, parse_json
from app.rag.retriever import Retrieved

SETTINGS = Settings(groq_api_key="test-key", groq_model="test-model")


def _retrieved() -> Retrieved:
    return Retrieved(
        chunks=[
            {
                "id": "flexi_cap::overview::0",
                "text": "Equity Flexi Cap Very High Risk Min. for SIP ₹100 Expense ratio 0.74%",
                "scheme_id": "flexi_cap",
                "scheme_name": "HDFC Flexi Cap Fund - Direct Plan Growth",
                "section": "Overview",
                "source_url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
                "page_title": "HDFC Flexi Cap Direct Plan Growth",
                "fetched_at": "2026-12-01T10:00:00+05:30",
                "chunk_index": 0,
                "distance": 0.15,
            }
        ],
        top_distance=0.15,
        scheme_filter="flexi_cap",
        section="expense ratio",
    )


class FakeHTTPError(Exception):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class FakeCompletions:
    def __init__(self, responses: list) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=item))])


class FakeClient:
    def __init__(self, responses: list) -> None:
        self.completions = FakeCompletions(responses)
        self.chat = SimpleNamespace(completions=self.completions)


@pytest.fixture
def sleeps(monkeypatch):
    recorded: list[float] = []
    monkeypatch.setattr(generator.time, "sleep", lambda seconds: recorded.append(seconds))
    return recorded


def _use(monkeypatch, client: FakeClient) -> None:
    monkeypatch.setattr(generator, "get_client", lambda: client)


FACTUAL_JSON = """
{"intent": "factual",
 "answer": "The expense ratio of HDFC Flexi Cap Fund is 0.74%.",
 "citation_url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
 "citation_label": "HDFC Flexi Cap Fund — Overview",
 "answered_from_sources": true}
"""


def test_generate_returns_normalized_factual(monkeypatch):
    client = FakeClient([FACTUAL_JSON])
    _use(monkeypatch, client)

    result = generate("What is the expense ratio of HDFC Flexi Cap Fund?", _retrieved(), SETTINGS)

    assert result["intent"] == "factual"
    assert result["answer"].startswith("The expense ratio")
    assert result["answered_from_sources"] is True
    assert result["citation_url"].endswith("hdfc-equity-fund-direct-growth")

    call = client.completions.calls[0]
    assert call["model"] == "test-model"
    assert call["response_format"] == {"type": "json_object"}
    assert call["messages"][0]["content"].startswith("You are a facts-only")
    assert "0.74%" in call["messages"][1]["content"]


def test_generate_skips_llm_when_retrieval_is_empty(monkeypatch):
    monkeypatch.setattr(
        generator, "get_client", lambda: pytest.fail("LLM must not be called without context")
    )

    result = generate("How to download a capital gains statement?", Retrieved([], 1.0, "amc"))

    assert result["intent"] == "not_in_sources"
    assert result["answered_from_sources"] is False
    assert result["citation_url"].startswith("https://groww.in/")


def test_generate_repairs_invalid_json_once(monkeypatch):
    client = FakeClient(["not json at all", FACTUAL_JSON])
    _use(monkeypatch, client)

    result = generate("expense ratio", _retrieved(), SETTINGS)

    assert result["intent"] == "factual"
    assert len(client.completions.calls) == 2
    repair_messages = client.completions.calls[1]["messages"]
    assert repair_messages[-1]["content"] == "Return valid JSON only."


def test_generate_falls_back_when_repair_also_fails(monkeypatch):
    client = FakeClient(["nope", "still nope"])
    _use(monkeypatch, client)

    result = generate("expense ratio", _retrieved(), SETTINGS)

    assert result["intent"] == "not_in_sources"
    assert len(client.completions.calls) == 2


def test_generate_retries_retryable_errors(monkeypatch, sleeps):
    client = FakeClient([FakeHTTPError(500), FACTUAL_JSON])
    _use(monkeypatch, client)

    result = generate("expense ratio", _retrieved(), SETTINGS)

    assert result["intent"] == "factual"
    assert len(client.completions.calls) == 2
    assert sleeps == [1]


def test_generate_raises_after_persistent_failure(monkeypatch, sleeps):
    client = FakeClient([FakeHTTPError(503), FakeHTTPError(503), FakeHTTPError(503)])
    _use(monkeypatch, client)

    with pytest.raises(GenerationError):
        generate("expense ratio", _retrieved(), SETTINGS)

    assert len(client.completions.calls) == 3
    assert sleeps == [1, 2]


def test_generate_does_not_retry_client_errors(monkeypatch, sleeps):
    client = FakeClient([FakeHTTPError(400)])
    _use(monkeypatch, client)

    with pytest.raises(GenerationError):
        generate("expense ratio", _retrieved(), SETTINGS)

    assert len(client.completions.calls) == 1
    assert sleeps == []


def test_generate_forces_not_in_sources_when_model_is_not_grounded(monkeypatch):
    ungrounded = """
    {"intent": "factual", "answer": "It is 1.2%.", "citation_url": "",
     "citation_label": "", "answered_from_sources": false}
    """
    client = FakeClient([ungrounded])
    _use(monkeypatch, client)

    result = generate("expense ratio", _retrieved(), SETTINGS)

    assert result["intent"] == "not_in_sources"
    assert result["answered_from_sources"] is False


def test_generate_requires_api_key(monkeypatch):
    monkeypatch.setattr(generator, "_client", None)
    monkeypatch.setattr(generator, "get_settings", lambda: Settings(groq_api_key=""))

    with pytest.raises(GenerationError, match="GROQ_API_KEY"):
        generate("expense ratio", _retrieved(), SETTINGS)

    generator.reset_client()


@pytest.mark.parametrize(
    "content",
    [
        FACTUAL_JSON,
        f"```json\n{FACTUAL_JSON}\n```",
        f"Here is the answer:\n{FACTUAL_JSON}\nThanks.",
    ],
)
def test_parse_json_tolerates_wrappers(content):
    assert parse_json(content)["intent"] == "factual"


def test_parse_json_rejects_non_objects():
    with pytest.raises(ValueError):
        parse_json("[1, 2, 3]")
    with pytest.raises(ValueError):
        parse_json("")
