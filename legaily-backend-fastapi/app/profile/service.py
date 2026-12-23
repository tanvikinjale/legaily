"""User profile — a display name and a self-declared role.

Stored at Firestore `profiles/{userId}` as a single document. That IS the
right shape here, unlike saved cases or draft templates, which are lists and
therefore use subcollections: a user has exactly one profile, so
`document(user_id).set()` overwriting it is correct rather than the bug it
would be elsewhere.

⚠️ THE ROLE IS DESCRIPTIVE, NOT AN AUTHORISATION CLAIM. Nothing in this app
grants or withholds anything based on it. The caller's identity is verified
(user_id comes from their Firebase ID token), but the role is whatever they
typed about themselves. It exists to personalise wording, not to gate
features; a permission would need a role assigned server-side.
"""
import asyncio
import logging

from starlette.concurrency import run_in_threadpool

from app.core.errors import ApiError
from app.core.firebase import get_firestore_client
from app.profile.schemas import MAX_NAME_LENGTH, ROLES

logger = logging.getLogger(__name__)

COLLECTION = "profiles"


def get_profile(user_id: str) -> dict:
    if not user_id:
        raise ApiError(400, "User ID is required.")

    try:
        snapshot = get_firestore_client().collection(COLLECTION).document(user_id).get()
    except Exception as exc:
        logger.error("Reading profile failed for %s: %s", user_id, exc)
        raise ApiError(500, "Could not load your profile") from exc

    # A user who has never saved one is not an error — return the empty
    # shape so the UI can render its form without special-casing a 404.
    data = snapshot.to_dict() if getattr(snapshot, "exists", False) else {}
    return {
        "userId": user_id,
        "displayName": (data or {}).get("displayName", ""),
        "role": (data or {}).get("role", ""),
    }


async def role_of(user_id: str) -> str:
    """The user's role, for the style of an AI answer (Doc.AI, chatbot,
    judgment explainer). A slow or failed lookup means plain language, not a
    failed request."""
    try:
        profile = await asyncio.wait_for(run_in_threadpool(get_profile, user_id), timeout=5)
        return profile["role"]
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not read the role of the user: %s", type(exc).__name__)
        return ""


def save_profile(user_id: str, display_name: str, role: str) -> dict:
    if not user_id:
        raise ApiError(400, "User ID is required.")

    display_name = (display_name or "").strip()
    role = (role or "").strip()

    if len(display_name) > MAX_NAME_LENGTH:
        raise ApiError(400, f"Display name must be {MAX_NAME_LENGTH} characters or fewer.")
    # Empty means "not set" and is allowed; anything else must be a known
    # value, so the field stays groupable instead of collecting free text.
    if role and role not in ROLES:
        raise ApiError(400, "That is not a valid role.")

    profile = {"displayName": display_name, "role": role}

    try:
        get_firestore_client().collection(COLLECTION).document(user_id).set(profile)
    except Exception as exc:
        logger.error("Saving profile failed for %s: %s", user_id, exc)
        raise ApiError(500, "Could not save your profile") from exc

    return {"userId": user_id, **profile}
