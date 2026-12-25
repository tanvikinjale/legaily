"""Pydantic models for /ask and /process_pdf/ — migrated from the
top-level main.py's QueryModel (required `query: str`, no default — a
request missing the key gets FastAPI's normal 422, same as the original).

Extended with Indian Kanoon's search filters. All optional, so the original
{"query": "..."} request body still works untouched.
"""
from typing import List, Literal, Optional

from uuid import UUID

from pydantic import BaseModel, Field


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


MAX_FACTS = 40
MAX_FACT_CHARS = 200

FactKind = Literal["date", "place", "person", "event", "document", "money", "stage", "other"]


class Fact(BaseModel):
    """One entry in a conversation's case file (app/genai/case_file.py)."""

    id: str = Field(pattern=r"^[a-z][a-z0-9]{0,15}$")
    kind: FactKind
    text: str = Field(min_length=1, max_length=MAX_FACT_CHARS)
    # The message it came from. Kept when the user rewords the fact.
    message_id: str = ""
    order: int = 0


class FactUpdate(BaseModel):
    """A change to the case file that the model proposes."""

    fact_id: str = ""  # Empty to add a fact.
    kind: FactKind = "other"
    text: str = ""  # Empty to remove one.
    quote: str = ""


class Judgment(BaseModel):
    """A search result the bot chose to show. Same field names as /ask."""

    case_id: str
    case_title: str
    court: str = ""
    date: str = ""
    url: str = ""
    source: str = ""  # "indiankanoon", or "local" for the offline dataset.


class ChatTurn(BaseModel):
    # "bot" rather than "model" because that's the vocabulary QueryPage.jsx
    # already uses for its own transcript; app/genai/chatbot.py maps it.
    role: Literal["user", "bot"]
    content: str
    # Only on bot turns. Part of the history so "explain step 2" works.
    potential_charges: List[str] = []
    rights: List[str] = []
    next_steps: List[str] = []
    follow_up_question: str = ""
    judgments: List[Judgment] = []
    searched_for: str = ""


class ChatRequest(BaseModel):
    user_message: str
    # True keeps the conversation in Firestore (app/chats), and its history is
    # then read from there. False stores nothing, so the caller has to send
    # `history` itself; it is ignored when saving.
    save: bool = False
    # Send the reply as it is written, as lines of JSON (see chat_stream in
    # app/genai/router.py). Otherwise one ChatResponse at the end.
    stream: bool = False
    # Like `history`: only for a conversation that isn't saved.
    facts: List[Fact] = Field(default=[], max_length=MAX_FACTS)
    history: List[ChatTurn] = Field(default=[], max_length=200)
    # The saved conversation to continue. Omitted for a new one.
    conversation_id: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9-]{1,64}$")
    # Chosen by the client and kept when it retries, so a message whose answer
    # got lost on the way back isn't answered (or stored) twice.
    message_id: Optional[UUID] = None


class ChatReply(BaseModel):
    lawyer_response: str
    potential_charges: List[str] = []
    rights: List[str] = []
    next_steps: List[str] = []
    # One question, when the answer depends on something the user hasn't said.
    follow_up_question: str = ""
    # When the bot searched for judgments: what it chose to show, and the words
    # it sent to Indian Kanoon.
    judgments: List[Judgment] = []
    searched_for: str = ""


class CaseSearch(BaseModel):
    """The bot asking for a judgment search. An empty query means no search."""

    query: str = ""
    supreme_court_only: bool = False


# See "style" in the prompt (app/genai/chatbot.py). Written just before the
# answer, so the model settles how long to be first.
AnswerStyle = Literal["greeting", "quick", "follow_up", "situation", "urgent"]


class ChatModelReply(BaseModel):
    """Gemini's response_schema. The order matters: fields are written top to
    bottom, so the facts are settled before the answer that relies on them."""

    fact_updates: List[FactUpdate] = []
    case_search: CaseSearch = CaseSearch()
    style: AnswerStyle = "situation"
    lawyer_response: str = ""
    potential_charges: List[str] = []
    rights: List[str] = []
    next_steps: List[str] = []
    follow_up_question: str = ""


class ChatSearchReply(BaseModel):
    """The response_schema once a search has been done. It has no case_search,
    so one message can never cause a second search."""

    style: AnswerStyle = "situation"
    lawyer_response: str
    judgments: List[int] = []  # Numbers from the list of results.
    potential_charges: List[str] = []
    rights: List[str] = []
    next_steps: List[str] = []
    follow_up_question: str = ""


class CitedSection(BaseModel):
    """A section the bot named, as printed in the Act (app/genai/statutes.py)."""

    code: str
    number: str
    heading: str = ""  # Empty if the Act has no such section.
    text: str = ""
    page: int = 0
    source: str = ""
    note: str = ""


class ChatResponse(ChatReply):
    """What /chatbot returns."""

    # Worked out from the reply each time, never stored.
    sections: List[CitedSection] = []

    conversation_id: Optional[str] = None
    # False if nothing was stored, whether by choice or because it failed.
    saved: bool = False
    # The conversation is too long to send whole; the oldest part was left out.
    history_trimmed: bool = False
    # Today, for this user. None if there is no limit or it isn't known.
    messages_left: Optional[int] = None
    # The whole case file after this message.
    facts: List[Fact] = []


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
