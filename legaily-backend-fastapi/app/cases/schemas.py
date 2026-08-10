"""Request/response models for /api/cases/*.

Unlike app/genai's schemas these aren't ports of anything — this package is
new, so the shapes are chosen rather than preserved.
"""
from typing import List, Optional

from pydantic import BaseModel


class Citation(BaseModel):
    case_id: str
    case_title: str
    url: str


class CaseDetail(BaseModel):
    case_id: str
    case_title: str
    court: str
    date: str
    text: str
    url: str
    cites: List[Citation] = []
    cited_by: List[Citation] = []
    # Indian Kanoon returns at most maxcites/maxcitedby entries above, but
    # reports the real totals separately — a landmark judgment showed 3
    # returned against 690 actual citing cases.
    num_cites: int = 0
    num_cited_by: int = 0
    source: str


class ExplainRequest(BaseModel):
    # Optional deep-translator target, same code set Docai.jsx already uses
    # for /process_pdf/ (e.g. "hi", "mr", "ta").
    translation_language: Optional[str] = None


class ExplainResponse(BaseModel):
    explanation: str
    # Present only when translation_language was supplied and succeeded —
    # matching /process_pdf/'s answer/translated_answer convention.
    translated_explanation: Optional[str] = None
    truncated: bool = False


class SavedCase(BaseModel):
    case_id: str
    case_title: str = ""
    court: str = ""
    date: str = ""
    url: str = ""


class SaveCaseRequest(SavedCase):
    # Comes from localStorage on the frontend and is NOT verified server-side
    # — see the caveat in app/cases/service.py.
    userId: str


class MessageResponse(BaseModel):
    message: str
