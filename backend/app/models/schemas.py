from typing import Literal

from pydantic import BaseModel, Field


class Citation(BaseModel):
    url: str
    label: str


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    history: list[ChatMessage] = Field(default_factory=list, max_length=8)


class ChatResponse(BaseModel):
    intent: str
    answer: str
    citation: Citation | None = None
    last_updated: str
    answered_from_sources: bool
    request_id: str
