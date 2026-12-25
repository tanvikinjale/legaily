"""FastAPI dependency for auth.

get_current_user() reads the `Authorization: Bearer <idToken>` header and
verifies it via firebase-admin, making identity request-scoped. This fixes
the process-global `auth.currentUser` bug documented in
migration/node-backend-inventory.md's "Auth mechanism" section — Node had
no per-request identity check at all; whichever user last signed in on the
shared server process is who `auth.currentUser` reflected, for everyone.
"""
from typing import Optional

from fastapi import Depends, Header

from app.auth import service
from app.core.errors import ApiError


# Plain `def`, not `async def`: verifying can fetch Google's signing certs over
# the network, so FastAPI must run it in the threadpool, off the event loop.
def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(401, "User not authenticated")
    token = authorization.split(" ", 1)[1].strip()
    claims = service.verify_firebase_token(token)
    if claims is None:
        raise ApiError(401, "User not authenticated")
    return claims


def get_current_user_id(current_user: dict = Depends(get_current_user)) -> str:
    """The caller's verified uid. Every route touching user-owned data takes
    its user id from here, never from the request's query, body or form."""
    return current_user["uid"]
