"""Saved chatbot conversations, /api/chats/*. Messages are added by POST
/chatbot, never here. Not rate limited: these cost nothing."""
from typing import List

from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user_id
from app.chats import service
from app.chats.schemas import ChatSummary, MessageResponse, SavedChat

router = APIRouter()


# Plain `def`: the Firestore client blocks, so FastAPI runs these in a thread.
@router.get("", response_model=List[ChatSummary])
def list_chats(user_id: str = Depends(get_current_user_id)):
    return service.list_chats(user_id)


@router.delete("", response_model=MessageResponse)
def delete_all(user_id: str = Depends(get_current_user_id)):
    service.delete_all_chats(user_id)
    return {"message": "All chats deleted"}


@router.get("/{chat_id}", response_model=SavedChat)
def get_chat(chat_id: str, user_id: str = Depends(get_current_user_id)):
    return service.get_chat(user_id, chat_id)


@router.delete("/{chat_id}", response_model=MessageResponse)
def delete_chat(chat_id: str, user_id: str = Depends(get_current_user_id)):
    service.delete_chat(user_id, chat_id)
    return {"message": "Chat deleted"}
