"""Response models for /api/chats/*. Messages reuse ChatTurn, so what is
stored, what the page renders and what Gemini gets as history are one shape."""
from typing import List

from pydantic import BaseModel, Field

from app.genai.schemas import MAX_FACT_CHARS, ChatTurn, CitedSection, Fact


class ChatSummary(BaseModel):
    id: str
    title: str
    updated_at: str


class SavedMessage(ChatTurn):
    id: str = ""
    sections: List[CitedSection] = []


class SavedChat(ChatSummary):
    messages: List[SavedMessage]
    facts: List[Fact]


class FactText(BaseModel):
    text: str = Field(max_length=MAX_FACT_CHARS)


class MessageResponse(BaseModel):
    message: str
