"""The advocate's diary. Plain `def` routes, so Firestore calls run in a
thread and don't hold up other requests."""
from typing import List

from fastapi import APIRouter, Depends, Path

from app.auth.dependencies import get_current_user_id
from app.diary import service
from app.diary.schemas import Matter, MessageResponse, SaveMatterRequest

router = APIRouter()

MatterId = Path(pattern=r"^[A-Za-z0-9-]{1,64}$")


@router.get("", response_model=List[Matter])
def list_matters(user_id: str = Depends(get_current_user_id)):
    return service.list_matters(user_id)


@router.put("/{matter_id}", response_model=Matter)
def save_matter(
    payload: SaveMatterRequest,
    matter_id: str = MatterId,
    user_id: str = Depends(get_current_user_id),
):
    """Create or update a matter, with all its hearings."""
    return service.save_matter(user_id, matter_id, payload.model_dump())


@router.delete("/{matter_id}", response_model=MessageResponse)
def delete_matter(matter_id: str = MatterId, user_id: str = Depends(get_current_user_id)):
    service.delete_matter(user_id, matter_id)
    return {"message": "Matter deleted successfully"}
