"""Request/response models for the user profile."""
from typing import List

from pydantic import BaseModel

# A fixed list rather than free text: it keeps the data clean enough to group
# or filter on later, and stops the field collecting typos and jokes. Served
# to the frontend by GET /api/profile/roles so the two cannot drift apart.
#
# NOTE: this is descriptive, not an authorisation claim. Nothing in the app
# grants permissions based on it — see app/profile/service.py.
ROLES: List[str] = [
    "Individual seeking legal help",
    "Advocate",
    "Law student",
    "Court staff",
    "Other",
]

MAX_NAME_LENGTH = 80


class Profile(BaseModel):
    userId: str
    displayName: str = ""
    role: str = ""


class SaveProfileRequest(BaseModel):
    # From localStorage, unverified server-side — same caveat as saved cases
    # and draft templates.
    userId: str
    displayName: str = ""
    role: str = ""
