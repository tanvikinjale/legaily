"""Profile endpoints — /api/profile.

Uses the ApiError {"error": ...} shape, like every other /api/* router.
"""
from typing import List

from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user_id
from app.profile import service
from app.profile.schemas import ROLES, Profile, SaveProfileRequest

router = APIRouter()


@router.get("/roles", response_model=List[str])
async def roles():
    """Served so the frontend's dropdown and the server's validation cannot
    drift apart. Declared before /{...} style routes as a habit."""
    return ROLES


@router.get("", response_model=Profile)
async def read(user_id: str = Depends(get_current_user_id)):
    return service.get_profile(user_id)


@router.put("", response_model=Profile)
async def save(payload: SaveProfileRequest, user_id: str = Depends(get_current_user_id)):
    return service.save_profile(user_id, payload.displayName, payload.role)
