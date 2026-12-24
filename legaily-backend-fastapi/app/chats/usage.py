"""How many chatbot messages a user has sent today: Firestore
chat_usage/{userId}, one small document holding only a date and a count.

Every message costs a Gemini request from an allowance the whole app shares,
so without this one person could use up everyone's day. In Firestore, unlike
the guards in app/core/limits.py, so a restart or a second worker doesn't
hand out a fresh allowance.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from google.cloud import firestore
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.firebase import get_firestore_client

logger = logging.getLogger(__name__)

INDIA = timezone(timedelta(hours=5, minutes=30))


class DailyLimitReached(Exception):
    # The numbers are here because this is shown INSTEAD of an answer, and
    # the person may have been writing about an emergency.
    message = (
        "You have used all your messages for today. You can send more after midnight. "
        "If you are in danger, call 112. If you are thinking of hurting yourself, call "
        "Tele-MANAS on 14416 (free, 24 hours). For free legal aid, call 15100."
    )


def today() -> str:
    return datetime.now(INDIA).date().isoformat()


def _add(transaction, document, day: str, change: int, limit: int) -> Optional[int]:
    """The new count, or None if it would go over the limit."""
    stored = document.get(transaction=transaction).to_dict() or {}
    count = stored.get("count", 0) if stored.get("day") == day else 0
    if change > 0 and count + change > limit:
        return None
    count = max(0, count + change)
    transaction.set(document, {"day": day, "count": count})
    return count


def _change(user_id: str, day: str, change: int) -> Optional[int]:
    client = get_firestore_client()
    document = client.collection("chat_usage").document(user_id)
    # A transaction, so messages sent at the same moment can't share a slot.
    return firestore.transactional(_add)(
        client.transaction(), document, day, change, settings.chatbot_daily_messages
    )


async def take(user_id: str, day: str) -> Optional[int]:
    """Count one message before it is answered. Returns how many are left, or
    None if that isn't known. If the count can't be reached the message goes
    through: the per-minute limit still applies, and someone may need help."""
    if settings.chatbot_daily_messages < 0:
        return None
    try:
        count = await asyncio.wait_for(run_in_threadpool(_change, user_id, day, 1), timeout=5)
    except Exception as exc:  # noqa: BLE001
        logger.error("Counting a chatbot message failed: %s", type(exc).__name__)
        return None
    if count is None:
        raise DailyLimitReached
    return settings.chatbot_daily_messages - count


async def give_back(user_id: str, day: str) -> None:
    """The message got no answer, so it doesn't count."""
    try:
        await asyncio.wait_for(run_in_threadpool(_change, user_id, day, -1), timeout=5)
    except Exception as exc:  # noqa: BLE001
        logger.error("Returning a chatbot message failed: %s", type(exc).__name__)
