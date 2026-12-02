from fastapi import APIRouter, HTTPException

from app.models.schemas import ChatRequest, ChatResponse
from app.rag.generator import GenerationError
from app.services.chat_service import handle_turn

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Answer one grounded question. 503 when the LLM is not configured/reachable."""
    try:
        return handle_turn(request.message, request.history)
    except GenerationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
