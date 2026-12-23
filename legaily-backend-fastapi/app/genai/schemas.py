"""Pydantic models for /ask and /process_pdf/ — migrated from the
top-level main.py's QueryModel (required `query: str`, no default — a
request missing the key gets FastAPI's normal 422, same as the original).

Extended with Indian Kanoon's search filters. All optional, so the original
{"query": "..."} request body still works untouched.
"""
from typing import List, Literal, Optional

from pydantic import BaseModel


class QueryModel(BaseModel):
    query: str
    # Indian Kanoon court filter: "supremecourt", "delhi", "bombay",
    # "tribunals", "judgments", ... See their /documentation/ for the full
    # list. Ignored by the local fallback, which is Supreme Court only.
    doctypes: Optional[str] = None
    # DD-MM-YYYY — Indian Kanoon's format, not ISO. The frontend converts.
    fromdate: Optional[str] = None
    todate: Optional[str] = None
    # 0-based, 10 results a page. Each page past the first is another
    # billed Indian Kanoon call, so the UI only fetches on demand.
    pagenum: int = 0


# --- /chatbot --------------------------------------------------------------
# The response shape is not new: QueryPage.jsx has rendered these four fields
# since before any backend served them (the route never existed). Matching it
# exactly means the frontend's transcript rendering needs no changes.


class ChatTurn(BaseModel):
    # "bot" rather than "model" because that's the vocabulary QueryPage.jsx
    # already uses for its own transcript; app/genai/chatbot.py maps it.
    role: Literal["user", "bot"]
    content: str


class ChatRequest(BaseModel):
    user_message: str
    # Optional so the original one-shot request body still works.
    history: List[ChatTurn] = []


class ChatReply(BaseModel):
    """Also used as Gemini's response_schema, so the model is constrained to
    return exactly these four fields."""

    lawyer_response: str
    potential_charges: List[str] = []
    rights: List[str] = []
    next_steps: List[str] = []


# --- /process_pdf/ ---------------------------------------------------------


class QuotedPassage(BaseModel):
    """What the model claims: a passage and the page it is on."""

    page: int
    quote: str


class DocumentModelReply(BaseModel):
    """Gemini's response_schema. `answer` comes first so that a reply cut off
    by the token limit loses its sources, not its answer."""

    answer: str
    sources: List[QuotedPassage]


class DocumentSource(QuotedPassage):
    """A passage after app/genai/citations.py has looked for it."""

    status: Literal["verified", "not_found", "unchecked"]


class DocumentReply(BaseModel):
    answer: str
    sources: List[DocumentSource] = []
