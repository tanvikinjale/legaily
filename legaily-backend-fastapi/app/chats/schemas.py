"""Response models for /api/chats/*. Messages reuse ChatTurn, so what is
stored, what the page renders and what Gemini gets as history are one shape."""
from typing import List

from pydantic import BaseModel

from app.genai.schemas import ChatTurn


class ChatSummary(BaseModel):
    id: str
    title: str
    updated_at: str


class SavedMessage(ChatTurn):
    id: str = ""


class SavedChat(ChatSummary):
    messages: List[SavedMessage]


class MessageResponse(BaseModel):
    message: str
