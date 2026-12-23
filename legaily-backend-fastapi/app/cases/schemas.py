"""Request/response models for /api/cases/*.

Unlike app/genai's schemas these aren't ports of anything — this package is
new, so the shapes are chosen rather than preserved.
"""
from typing import List, Literal, Optional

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
    # A key of rag.LANGUAGES. English when omitted.
    translation_language: Optional[str] = None


class QuotedText(BaseModel):
    quote: str


class ExplainModelReply(BaseModel):
    """Gemini's response_schema; `answer` first, see rag.parse_reply."""

    answer: str
    sources: List[QuotedText]


class JudgmentSource(QuotedText):
    status: Literal["verified", "not_found"]
    # Index into text.split("\n\n"), so the reader can jump to it.
    paragraph: Optional[int] = None


class ExplainResponse(BaseModel):
    explanation: str
    # The middle of the judgment was left out because it was too long.
    truncated: bool = False
    sources: List[JudgmentSource] = []
    # The profile role that set the style, or null for plain language.
    written_for: Optional[str] = None


class SavedCase(BaseModel):
    case_id: str
    case_title: str = ""
    court: str = ""
    date: str = ""
    url: str = ""


class MessageResponse(BaseModel):
    message: str
