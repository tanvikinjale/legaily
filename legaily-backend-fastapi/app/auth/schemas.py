"""Pydantic request/response models for auth.

Field names and casing match legaily-backend-node/controllers/authController.js's
JSON output exactly — including Firebase's camelCase `emailVerified` — since
the React frontend is not being changed as part of this migration (see
migration/plan.md §2, §5).

email/password default to "" rather than being required: Node's checks are
`if (!email || !password)`, a manual truthy check that treats a missing key
and an empty string identically and returns a 400 either way. Making these
fields required in the Pydantic model would instead make FastAPI reject a
missing key with its own 422 validation-error shape (`{"detail": [...]}`),
which is not the shape Node returns — defaults keep that check inside
app/auth/service.py where it can reproduce Node's exact 400 shape.
"""
from typing import Optional

from pydantic import BaseModel


class RegisterRequest(BaseModel):
    email: str = ""
    password: str = ""


class LoginRequest(BaseModel):
    email: str = ""
    password: str = ""


class FirebaseUser(BaseModel):
    uid: str
    email: Optional[str] = None
    emailVerified: bool = False


class UserResponse(BaseModel):
    message: str
    user: FirebaseUser


class LogoutResponse(BaseModel):
    message: str


class GetUserResponse(BaseModel):
    userId: str
    email: Optional[str] = None
    emailVerified: bool = False


class ErrorResponse(BaseModel):
    error: str
