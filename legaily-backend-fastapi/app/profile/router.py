"""Profile endpoints — /api/profile.

Uses the ApiError {"error": ...} shape, like every other /api/* router.
"""
from typing import List

from fastapi import APIRouter, Query

from app.profile import service
from app.profile.schemas import ROLES, Profile, SaveProfileRequest

router = APIRouter()


@router.get("/roles", response_model=List[str])
async def roles():
    """Served so the frontend's dropdown and the server's validation cannot
    drift apart. Declared before /{...} style routes as a habit."""
    return ROLES


@router.get("", response_model=Profile)
async def read(userId: str = Query("")):
    return service.get_profile(userId)


@router.put("", response_model=Profile)
async def save(payload: SaveProfileRequest):
    return service.save_profile(payload.userId, payload.displayName, payload.role)
