"""Saved chatbot conversations: Firestore chats/{userId}/conversations/{id}.

One document per conversation, messages in an array, rather than a messages
subcollection: deleting (or expiring) the document then deletes everything in
it, where Firestore would leave a subcollection behind. The price is the 1MB
document limit, hence is_full().

Conversations expire RETENTION after their last message. That is enforced
here (an expired chat is never returned, and is deleted the next time its
owner lists their chats). Someone who never comes back needs Firestore's own
TTL policy on `expires_at`; see CLAUDE.md.

These chats can hold very sensitive facts. Never log message text.
"""
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from google.api_core.exceptions import AlreadyExists, NotFound
from google.cloud import firestore

from app.core.errors import ApiError
from app.core.firebase import get_firestore_client
from app.genai.chatbot import cited_sections
from app.genai.schemas import ChatReply, ChatTurn, Fact

logger = logging.getLogger(__name__)

RETENTION = timedelta(days=90)
MAX_TITLE = 60
# Firestore's limit is 1,048,576 bytes. Leaves room for one more exchange.
MAX_CHAT_BYTES = 900_000
_DELETE_BATCH = 400  # Firestore allows 500 writes a batch.


def _collection(user_id: str):
    return get_firestore_client().collection("chats").document(user_id).collection("conversations")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _expired(chat: dict) -> bool:
    return chat["expires_at"] <= _now()


def _summary(chat_id: str, chat: dict) -> dict:
    return {"id": chat_id, "title": chat["title"], "updated_at": chat["updated_at"].isoformat()}


def _title(message: str) -> str:
    text = " ".join(message.split())
    return text if len(text) <= MAX_TITLE else text[: MAX_TITLE - 1].rstrip() + "…"


def find_chat(user_id: str, chat_id: str) -> Optional[dict]:
    """The stored conversation: `messages`, oldest first, and `facts`. None if
    there is no such conversation, it has expired, or it is someone else's."""
    try:
        snapshot = _collection(user_id).document(chat_id).get()
    except Exception as exc:
        logger.error("Loading a chat failed for %s: %s", user_id, exc)
        raise ApiError(503, "Your saved chats can't be reached right now. Please try again.") from exc
    if not snapshot.exists:
        return None
    chat = snapshot.to_dict()
    if _expired(chat):
        return None
    # Stored as a map by id, so facts can be written one at a time.
    facts = [Fact.model_validate(fact) for fact in chat.get("facts", {}).values()]
    return {**chat, "facts": sorted(facts, key=lambda fact: fact.order)}


def get_chat(user_id: str, chat_id: str) -> dict:
    chat = find_chat(user_id, chat_id)
    if chat is None:
        raise ApiError(404, "This chat no longer exists.")
    messages = [
        {**m, "sections": cited_sections(ChatTurn.model_validate(m))} if m["role"] == "bot" else m
        for m in chat["messages"]
    ]
    return {**_summary(chat_id, chat), "messages": messages, "facts": chat["facts"]}


def is_full(messages: List[dict]) -> bool:
    return len(json.dumps(messages, ensure_ascii=False).encode("utf-8")) > MAX_CHAT_BYTES


def stored_reply(messages: List[dict], message_id: str) -> Optional[ChatReply]:
    """The answer already given to this message, if it was sent before."""
    for message, following in zip(messages, messages[1:]):
        if message["id"] == message_id and message["role"] == "user":
            return ChatReply.model_validate({**following, "lawyer_response": following["content"]})
    return None


def save_exchange(
    user_id: str,
    chat_id: str,
    message_id: str,
    text: str,
    reply: ChatReply,
    *,
    is_new: bool,
    facts_before: List[Fact],
    facts: List[Fact],
) -> bool:
    """Store a question, its answer and what changed in the case file in one
    write, so a chat never holds one without the others. Returns False instead of raising: the user should
    still get an answer that has already been paid for."""
    now = _now()
    exchange = [
        {"id": message_id, "role": "user", "content": text},
        {
            "id": f"{message_id}-reply",
            "role": "bot",
            "content": reply.lawyer_response,
            **reply.model_dump(exclude={"lawyer_response"}),
        },
    ]
    times = {"updated_at": now, "expires_at": now + RETENTION}
    try:
        document = _collection(user_id).document(chat_id)
        if is_new:
            stored = {fact.id: fact.model_dump() for fact in facts}
            document.create(
                {"title": _title(text), "messages": exchange, "facts": stored, **times}
            )
        else:
            # ArrayUnion appends on the server, so two tabs can't overwrite
            # each other. update() fails on a missing document, so a chat
            # deleted while its answer was being written stays deleted.
            document.update(
                {
                    "messages": firestore.ArrayUnion(exchange),
                    **_fact_changes(facts_before, facts),
                    **times,
                }
            )
    except AlreadyExists:
        return True  # The same first message, sent twice at once.
    except NotFound:
        return False
    except Exception as exc:
        # Type only: Firestore errors can quote the data they rejected.
        logger.error("Saving a chat failed for %s: %s", user_id, type(exc).__name__)
        return False
    return True


def _fact_changes(before: List[Fact], after: List[Fact]) -> dict:
    """Only what changed, as field paths, so facts another tab wrote stay."""
    old, new = ({fact.id: fact for fact in facts} for facts in (before, after))
    changed = {f"facts.{i}": f.model_dump() for i, f in new.items() if f != old.get(i)}
    removed = {f"facts.{i}": firestore.DELETE_FIELD for i in old if i not in new}
    return {**changed, **removed}


def set_fact(user_id: str, chat_id: str, fact_id: str, text: Optional[str]) -> None:
    """The user's own correction to the case file. None deletes the fact."""
    chat = find_chat(user_id, chat_id)
    fact = next((f for f in chat["facts"] if f.id == fact_id), None) if chat else None
    if fact is None:
        raise ApiError(404, "That detail is no longer in this chat.")
    after = [] if text is None else [fact.model_copy(update={"text": text})]
    changes = _fact_changes([fact], after)
    if not changes:
        return
    try:
        _collection(user_id).document(chat_id).update(changes)
    except NotFound as exc:
        raise ApiError(404, "This chat no longer exists.") from exc
    except Exception as exc:
        logger.error("Editing a case file failed for %s: %s", user_id, type(exc).__name__)
        raise ApiError(500, "Error saving that change") from exc


def list_chats(user_id: str) -> List[dict]:
    """Newest first, without messages. Also clears out expired chats."""
    try:
        documents = list(
            _collection(user_id).select(["title", "updated_at", "expires_at"]).stream()
        )
    except Exception as exc:
        logger.error("Listing chats failed for %s: %s", user_id, exc)
        raise ApiError(500, "Error listing chats") from exc

    live, expired = [], []
    for document in documents:
        chat = document.to_dict()
        if _expired(chat):
            expired.append(document.reference)
        else:
            live.append(_summary(document.id, chat))
    if expired:
        try:
            _delete(expired)
        except Exception as exc:
            logger.error("Deleting expired chats failed for %s: %s", user_id, exc)
    return sorted(live, key=lambda c: c["updated_at"], reverse=True)


def delete_chat(user_id: str, chat_id: str) -> None:
    try:
        _collection(user_id).document(chat_id).delete()
    except Exception as exc:
        logger.error("Deleting a chat failed for %s: %s", user_id, exc)
        raise ApiError(500, "Error deleting chat") from exc


def delete_all_chats(user_id: str) -> None:
    try:
        _delete([document.reference for document in _collection(user_id).select([]).stream()])
    except Exception as exc:
        logger.error("Deleting all chats failed for %s: %s", user_id, exc)
        raise ApiError(500, "Error deleting chats") from exc


def _delete(references: list) -> None:
    for start in range(0, len(references), _DELETE_BATCH):
        batch = get_firestore_client().batch()
        for reference in references[start : start + _DELETE_BATCH]:
            batch.delete(reference)
        batch.commit()
