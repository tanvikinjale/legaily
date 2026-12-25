"""Saved chatbot conversations, /api/chats/*. Messages are added by POST
/chatbot, never here. Not rate limited: these cost nothing."""
from typing import List

from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user_id
from app.chats import service
from app.chats.schemas import ChatSummary, FactText, MessageResponse, SavedChat
from app.core.errors import ApiError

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


@router.patch("/{chat_id}/facts/{fact_id}", response_model=MessageResponse)
def edit_fact(
    chat_id: str, fact_id: str, payload: FactText, user_id: str = Depends(get_current_user_id)
):
    text = " ".join(payload.text.split())
    if not text:
        raise ApiError(400, "Please write something, or delete this detail.")
    service.set_fact(user_id, chat_id, fact_id, text)
    return {"message": "Saved"}


@router.delete("/{chat_id}/facts/{fact_id}", response_model=MessageResponse)
def delete_fact(chat_id: str, fact_id: str, user_id: str = Depends(get_current_user_id)):
    service.set_fact(user_id, chat_id, fact_id, None)
    return {"message": "Deleted"}
