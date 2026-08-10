"""User profile — a display name and a self-declared role.

Stored at Firestore `profiles/{userId}` as a single document. That IS the
right shape here, unlike saved cases or draft templates, which are lists and
therefore use subcollections: a user has exactly one profile, so
`document(user_id).set()` overwriting it is correct rather than the bug it
would be elsewhere.

⚠️ THE ROLE IS DESCRIPTIVE, NOT AN AUTHORISATION CLAIM. Nothing in this app
grants or withholds anything based on it — `/api/*` is unauthenticated, and
`userId` arrives unverified from the frontend's localStorage, so anyone could
set anyone's role to anything. It exists to personalise wording, not to gate
features. If a permission ever depends on it, that has to be preceded by
verifying a Firebase ID token per request (app/auth/service.py has the
machinery) and by deriving the role server-side rather than trusting a POST.
"""
import logging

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
