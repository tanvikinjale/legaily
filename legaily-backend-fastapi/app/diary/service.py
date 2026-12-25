"""The advocate's diary: Firestore diary/{userId}/matters/{id}, one document
per matter with all its hearings, so its history is read and saved together.

Matters name clients. Never log their contents.
"""
import logging
from typing import List, Optional

from google.cloud import firestore

from app.core.errors import ApiError
from app.core.firebase import get_firestore_client

logger = logging.getLogger(__name__)


def _matters(user_id: str):
    return get_firestore_client().collection("diary").document(user_id).collection("matters")


def list_matters(user_id: str) -> List[dict]:
    try:
        return [doc.to_dict() for doc in _matters(user_id).stream()]
    except Exception as exc:
        logger.error("Listing the diary failed: %s", type(exc).__name__)
        raise ApiError(500, "Error fetching your diary") from exc


def _write(transaction, document, matter: dict, revision: int) -> Optional[dict]:
    """The saved matter, or None if it changed since `revision`."""
    stored = document.get(transaction=transaction)
    current = stored.to_dict() if stored.exists else None
    latest = current.get("revision", 0) if current else 0
    if latest != revision:
        # The same save sent again, because its answer got lost, is fine.
        if current and {**current, "revision": 0} == {**matter, "revision": 0}:
            return current
        return None
    saved = {**matter, "revision": latest + 1}
    transaction.set(document, saved)
    return saved


def save_matter(user_id: str, matter_id: str, matter: dict) -> dict:
    revision = matter.pop("revision")
    matter = {**matter, "id": matter_id}
    matter["hearings"] = sorted(matter["hearings"], key=lambda h: (h["date"], h["time"]))
    try:
        client = get_firestore_client()
        document = client.collection("diary").document(user_id).collection("matters").document(matter_id)
        saved = firestore.transactional(_write)(client.transaction(), document, matter, revision)
    except Exception as exc:
        logger.error("Saving a matter failed: %s", type(exc).__name__)
        raise ApiError(500, "Error saving to your diary") from exc
    if saved is None:
        raise ApiError(409, "This matter was changed or deleted somewhere else.")
    return saved


def delete_matter(user_id: str, matter_id: str) -> None:
    try:
        _matters(user_id).document(matter_id).delete()
    except Exception as exc:
        logger.error("Deleting a matter failed: %s", type(exc).__name__)
        raise ApiError(500, "Error deleting from your diary") from exc
