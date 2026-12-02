"""Phase 5 API wiring tests — handle_turn is stubbed, no network."""

from fastapi.testclient import TestClient

from app.api import chat as chat_api
from app.main import app
from app.models.schemas import ChatResponse, Citation
from app.rag.generator import GenerationError

client = TestClient(app)


def _response() -> ChatResponse:
    return ChatResponse(
        intent="factual",
        answer="The expense ratio is 0.74%.\n\nLast updated from sources: 01 Dec 2026",
        citation=Citation(
            url="https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
            label="HDFC Flexi Cap Fund — Overview",
        ),
        last_updated="01 Dec 2026",
        answered_from_sources=True,
        request_id="req_test",
    )


def test_chat_returns_assembled_response(monkeypatch):
    monkeypatch.setattr(chat_api, "handle_turn", lambda message, history: _response())

    response = client.post("/api/chat", json={"message": "expense ratio?"})

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "factual"
    assert body["answered_from_sources"] is True
    assert body["citation"]["label"] == "HDFC Flexi Cap Fund — Overview"
    assert "Last updated from sources: 01 Dec 2026" in body["answer"]


def test_chat_returns_503_when_generation_is_unavailable(monkeypatch):
    def boom(message, history):
        raise GenerationError("GROQ_API_KEY is not configured")

    monkeypatch.setattr(chat_api, "handle_turn", boom)

    response = client.post("/api/chat", json={"message": "expense ratio?"})

    assert response.status_code == 503
    assert "GROQ_API_KEY" in response.json()["detail"]


def test_chat_rejects_empty_message():
    response = client.post("/api/chat", json={"message": ""})
    assert response.status_code == 422


def test_health_reports_llm_configuration():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert "llm_configured" in response.json()


def test_chat_blocks_pii_without_calling_the_llm():
    response = client.post("/api/chat", json={"message": "My PAN is ABCDE1234F, check my folio"})

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "out_of_scope"
    assert body["citation"] is None
    assert body["answered_from_sources"] is False
    assert "ABCDE1234F" not in body["answer"]
    assert "Last updated from sources:" in body["answer"]


def test_chat_refuses_advice_with_a_scheme_link():
    response = client.post("/api/chat", json={"message": "Should I buy HDFC Mid Cap Fund?"})

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "advice"
    assert body["citation"]["url"].endswith("hdfc-mid-cap-fund-direct-growth")
    assert body["answered_from_sources"] is False


def test_chat_refuses_performance_with_a_link():
    response = client.post(
        "/api/chat", json={"message": "What returns did ELSS give last year?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "performance"
    assert body["citation"]["url"].endswith("hdfc-elss-tax-saver-fund-direct-plan-growth")
