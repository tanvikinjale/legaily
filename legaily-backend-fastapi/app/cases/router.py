"""Case reading, explanation and saved-case endpoints — /api/cases/*.

New in this pass; nothing here is a port, so unlike app/genai these shapes
weren't inherited. Errors use ApiError's {"error": ...} shape, matching the
other /api/* routers (auth, documents, drafts). POST /ask keeps FastAPI's
{"detail": ...} — that split is pre-existing and explained in app/main.py.

Route order matters: /saved is declared before /{tid} so that a GET for
/api/cases/saved isn't captured by the path parameter.
"""
from typing import List

from fastapi import APIRouter, Query

from app.cases import service
from app.core.guards import RateLimitError
from app.cases.schemas import (
    CaseDetail,
    ExplainRequest,
    ExplainResponse,
    MessageResponse,
    SaveCaseRequest,
    SavedCase,
)

router = APIRouter()


@router.get("/saved", response_model=List[SavedCase])
async def list_saved(userId: str = Query("")):
    return service.list_saved_cases(userId)


@router.post("/saved", response_model=MessageResponse)
async def save(payload: SaveCaseRequest):
    case = payload.model_dump(exclude={"userId"})
    service.save_case(payload.userId, case)
    return {"message": "Case saved successfully"}


@router.delete("/saved/{case_id}", response_model=MessageResponse)
async def delete_saved(case_id: str, userId: str = Query("")):
    service.delete_saved_case(userId, case_id)
    return {"message": "Case removed successfully"}


@router.get("/{tid}", response_model=CaseDetail, dependencies=[RateLimitError])
async def get_case(tid: str):
    """Costs Rs 0.20 against the Indian Kanoon prepaid balance when not
    already cached."""
    return await service.fetch_case(tid)


@router.post("/{tid}/explain", response_model=ExplainResponse, dependencies=[RateLimitError])
async def explain(tid: str, payload: ExplainRequest = ExplainRequest()):
    return await service.explain_case(tid, payload.translation_language)
