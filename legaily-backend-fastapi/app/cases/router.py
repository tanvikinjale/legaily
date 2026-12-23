"""Case reading, explanation and saved-case endpoints — /api/cases/*.

New in this pass; nothing here is a port, so unlike app/genai these shapes
weren't inherited. Errors use ApiError's {"error": ...} shape, matching the
other /api/* routers (auth, documents, drafts). POST /ask keeps FastAPI's
{"detail": ...} — that split is pre-existing and explained in app/main.py.

Route order matters: /saved is declared before /{tid} so that a GET for
/api/cases/saved isn't captured by the path parameter.
"""
from typing import List

from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user_id
from app.cases import service
from app.core.guards import RateLimitError
from app.profile.service import role_of
from app.cases.schemas import (
    CaseDetail,
    ExplainRequest,
    ExplainResponse,
    MessageResponse,
    NoteRequest,
    SaveCaseRequest,
    SavedCase,
)

router = APIRouter()


# Plain `def`, not async: the Firestore client blocks, so FastAPI runs these in
# a thread instead of holding up every other request.
@router.get("/saved", response_model=List[SavedCase])
def list_saved(user_id: str = Depends(get_current_user_id)):
    return service.list_saved_cases(user_id)


@router.post("/saved", response_model=MessageResponse)
def save(payload: SaveCaseRequest, user_id: str = Depends(get_current_user_id)):
    service.save_case(user_id, payload.model_dump())
    return {"message": "Case saved successfully"}


@router.patch("/saved/{case_id}", response_model=MessageResponse)
def set_note(case_id: str, payload: NoteRequest, user_id: str = Depends(get_current_user_id)):
    service.set_saved_case_note(user_id, case_id, payload.note)
    return {"message": "Note saved successfully"}


@router.delete("/saved/{case_id}", response_model=MessageResponse)
def delete_saved(case_id: str, user_id: str = Depends(get_current_user_id)):
    service.delete_saved_case(user_id, case_id)
    return {"message": "Case removed successfully"}


@router.get("/{tid}", response_model=CaseDetail, dependencies=[RateLimitError])
async def get_case(tid: str):
    """Costs Rs 0.20 against the Indian Kanoon prepaid balance when not
    already cached."""
    return await service.fetch_case(tid)


@router.post("/{tid}/explain", response_model=ExplainResponse, dependencies=[RateLimitError])
async def explain(
    tid: str,
    payload: ExplainRequest = ExplainRequest(),
    user_id: str = Depends(get_current_user_id),
):
    return await service.explain_case(tid, payload.translation_language, await role_of(user_id))
