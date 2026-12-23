"""Request/response models for /api/cases/*.

Unlike app/genai's schemas these aren't ports of anything — this package is
new, so the shapes are chosen rather than preserved.
"""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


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


MAX_NOTE_LENGTH = 1000


class SaveCaseRequest(BaseModel):
    # "/" would break out of the Firestore document path.
    case_id: str = Field(min_length=1, max_length=100, pattern=r"^[^/]+$")
    case_title: str = Field("", max_length=1000)
    court: str = Field("", max_length=200)
    date: str = Field("", max_length=50)
    url: str = Field("", max_length=300)
    # Sent for offline cases only: they have no judgment to open later.
    description: str = Field("", max_length=5000)


class SavedCase(BaseModel):
    """Read back from Firestore, so without limits: cases saved before the
    newer fields existed must still list."""

    case_id: str
    case_title: str = ""
    court: str = ""
    date: str = ""
    url: str = ""
    description: str = ""
    note: str = ""
    # ISO 8601, UTC. Empty for cases saved before this was recorded.
    saved_at: str = ""
    source: Literal["indiankanoon", "local"]


class NoteRequest(BaseModel):
    note: str = Field(max_length=MAX_NOTE_LENGTH)


class MessageResponse(BaseModel):
    message: str
