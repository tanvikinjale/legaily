"""Auth business logic — migrated from
legaily-backend-node/controllers/authController.js (see migration/plan.md §2).

Node called Firebase's *client* SDK (`firebase/auth`) server-side to do
password sign-up/sign-in, then trusted whatever local User object the SDK
handed back with no server-side verification. firebase-admin cannot verify
passwords (only the client SDK or the Identity Toolkit REST API can), so
this module calls the REST API directly for signUp/signInWithPassword, then
cryptographically verifies the ID token that call returns via
firebase-admin before building the response. That's strictly more correct
than what Node did, while still returning the exact same JSON shape.
"""
import logging
from typing import Optional

import requests
from firebase_admin import auth as firebase_auth

from app.core.config import settings
from app.core.errors import ApiError
from app.core.firebase import get_firebase_app

logger = logging.getLogger(__name__)

_IDENTITY_TOOLKIT_URL = "https://identitytoolkit.googleapis.com/v1/accounts:{action}"

# Best-effort mapping from Identity Toolkit error codes to the kind of
# message text the Firebase JS SDK's error.message used to produce (what
# Node's catch blocks passed straight through). Not guaranteed
# byte-identical for every code — nothing in the frontend parses this
# string's content, it only checks for the presence of an "error" key.
_ERROR_MESSAGES = {
    "EMAIL_EXISTS": "Firebase: Error (auth/email-already-in-use).",
    "EMAIL_NOT_FOUND": "Firebase: Error (auth/user-not-found).",
    "INVALID_PASSWORD": "Firebase: Error (auth/wrong-password).",
    "INVALID_LOGIN_CREDENTIALS": "Firebase: Error (auth/invalid-credential).",
    "INVALID_EMAIL": "Firebase: Error (auth/invalid-email).",
    "WEAK_PASSWORD": "Firebase: Error (auth/weak-password).",
    "MISSING_PASSWORD": "Firebase: Error (auth/missing-password).",
}


class _IdentityToolkitError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _identity_toolkit_call(action: str, payload: dict) -> dict:
    """POST to Identity Toolkit's accounts:{action}. Split out as its own
    function so tests can monkeypatch it and never make a real network call."""
    url = _IDENTITY_TOOLKIT_URL.format(action=action)
    response = requests.post(url, params={"key": settings.firebase_api_key}, json=payload, timeout=10)
    body = response.json()
    if response.status_code >= 400:
        code = body.get("error", {}).get("message", "UNKNOWN_ERROR")
        raise _IdentityToolkitError(code)
    return body


# firebase-admin defaults clock_skew_seconds=0, i.e. ZERO tolerance: a token
# whose `iat` is even one second ahead of the local clock is rejected with
# "Token used too early". Because we verify a token we ourselves just
# requested, any local clock lag at all breaks registration and login —
# observed here with a machine running 2.4s behind Google. 30s absorbs
# realistic drift; against a 3600s token lifetime it widens the expiry
# window by under 1%, which is the standard tradeoff for this setting.
_CLOCK_SKEW_SECONDS = 30


def _verified_user(id_token: str) -> dict:
    """Cryptographically verify the token Identity Toolkit just issued and
    return the subset of claims Node's `user` object shape needs (uid,
    email, emailVerified) — the only fields SignIn.jsx/Signup.jsx read."""
    decoded = firebase_auth.verify_id_token(
        id_token, app=get_firebase_app(), clock_skew_seconds=_CLOCK_SKEW_SECONDS
    )
    return {
        "uid": decoded["uid"],
        "email": decoded.get("email"),
        "emailVerified": decoded.get("email_verified", False),
    }


def register_user(email: str, password: str) -> dict:
    if not email or not password:
        raise ApiError(400, "Email and password are required")
    try:
        result = _identity_toolkit_call(
            "signUp", {"email": email, "password": password, "returnSecureToken": True}
        )
    except _IdentityToolkitError as exc:
        # Node's registerUser catch always responds 500 with error.message,
        # even for what look like client errors (e.g. EMAIL_EXISTS) —
        # preserved here rather than "corrected" to 400/409, since that's
        # the exact status code the frontend's error handling already
        # tolerates today (see migration/gap-analysis.md).
        raise ApiError(500, _ERROR_MESSAGES.get(exc.code, exc.code)) from exc
    return {"message": "User registered successfully", "user": _verified_user(result["idToken"])}


def login_user(email: str, password: str) -> dict:
    if not email or not password:
        raise ApiError(400, "Email and password are required")
    try:
        result = _identity_toolkit_call(
            "signInWithPassword", {"email": email, "password": password, "returnSecureToken": True}
        )
    except _IdentityToolkitError as exc:
        # Node's loginUser catch collapses every failure reason (wrong
        # password, unknown user, network error, ...) into the same
        # generic 401 — preserved exactly, including the loss of detail.
        raise ApiError(401, "Invalid credentials") from exc
    return {"message": "User logged in successfully", "user": _verified_user(result["idToken"])}


def verify_firebase_token(id_token: str) -> Optional[dict]:
    """Used by app/auth/dependencies.get_current_user. Returns None for a bad
    token (the caller's problem -> 401) but raises a 503 when WE can't check
    one: missing service account, or no network for Google's signing certs.
    Reporting those as 401 once hid a mistyped credentials path behind what
    looked like every user being signed out."""
    if not id_token:
        return None
    try:
        return _verified_user(id_token)
    except firebase_auth.InvalidIdTokenError as exc:  # includes expired
        logger.info("Rejected an ID token: %s", type(exc).__name__)
        return None
    except Exception as exc:
        logger.error("Cannot verify ID tokens, check the Firebase setup: %s", exc)
        raise ApiError(503, "Sign-in can't be checked right now. Please try again later.") from exc
