"""Gemini call site, and whole-document Q&A for /process_pdf/.

The module name is historical: this used to be a retrieval pipeline
(extract text -> chunk -> embed -> top-4 chunks -> answer). That was the
wrong tool for most of what Doc.AI does. "Summarize the document" against a
30-page agreement summarized the four 1,000-character chunks that happened
to sit nearest the word "summarize", and the user had no way to tell. It
also returned nothing for scanned PDFs, since PyPDF2 only reads a text layer
and many Indian court papers are scans.

Now the PDF itself goes to Gemini, which reads every page (text, layout and
scanned images alike) within its context window. No chunking or embedding
step remains (text is extracted only to check quotes, see citations.py), so `/process_pdf/` costs one generation call and no
embed quota. That matters because the embed quota is shared with /ask's
local fallback.

Two transport paths, chosen by size:

  * <= INLINE_MAX_BYTES: sent inline with the request. Nothing is stored on
    Google's side, which is the right default for legal documents.
  * larger (up to MAX_PDF_BYTES): inline requests are capped at ~20MB in
    total, so the file goes through the Files API. It is deleted as soon as
    the answer comes back, rather than left for the 48h auto-expiry.

Tradeoff, accepted deliberately: every question re-sends the whole document,
roughly 258 input tokens per page. That's affordable on Flash for documents
of this size, and much more useful than an answer built from four fragments.
"""
import asyncio
import io
import json
import logging
from typing import Callable, Optional, TypeVar

from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.core import tracing
from app.core.config import settings
from app.core.text import strip_markdown
from app.genai.citations import check_quotes
from app.genai.embeddings import get_client
from app.genai.schemas import DocumentModelReply, DocumentReply

logger = logging.getLogger(__name__)

Reply = TypeVar("Reply", bound=BaseModel)

PDF_MIME = "application/pdf"

# Matches the 40MB ceiling Docai.jsx advertises and enforces client-side,
# and sits under the Files API's 50MB per-file limit.
MAX_PDF_BYTES = 40 * 1024 * 1024
# Inline requests are capped at 20MB in total, prompt included. Leave room.
INLINE_MAX_BYTES = 18 * 1024 * 1024

# How long to wait for an uploaded file to finish server-side processing.
# PDFs are normally ACTIVE immediately; this bounds the pathological case.
_FILE_POLL_SECONDS = 1.0
_FILE_POLL_ATTEMPTS = 30

# Codes Docai.jsx offers, mapped to names: the model follows "write in
# Marathi" more reliably than "write in mr". Kept server-side, so an unknown
# code is a clear 400 rather than an answer in a guessed language.
LANGUAGES = {
    "en": "English",
    "as": "Assamese",
    "bn": "Bengali",
    "gu": "Gujarati",
    "hi": "Hindi",
    "kn": "Kannada",
    "ml": "Malayalam",
    "mr": "Marathi",
    "ne": "Nepali",
    "or": "Odia",
    "pa": "Punjabi",
    "ta": "Tamil",
    "te": "Telugu",
    "ur": "Urdu",
}

# Who the answer is written for, by the role on the user's profile (values
# from app/profile/schemas.ROLES). Style only: the accuracy rules below are the
# same for everyone, and the role is self-declared, so it must never unlock
# anything. Roles not listed here get the plain-language default.
_DEFAULT_AUDIENCE = """The person may have no legal training.
- Use plain, everyday words. Explain any legal term in brackets the first time you use it.
- Where it helps, say what a clause means for them in practice."""

AUDIENCES = {
    "Advocate": """The person is an advocate.
- Write as you would to a colleague: precise legal terms, no explanations of basic ones.
- Refer to clause and paragraph numbers. Lead with obligations, liabilities, deadlines and conditions.
- Point out ambiguous, missing or inconsistent terms where they bear on the request.
- If asked to simplify, use everyday words after all. They may be preparing it for a client.""",
    "Law student": """The person is a law student.
- Use the correct legal terms, with a short explanation in brackets of any beyond the basics.
- Refer to clause and paragraph numbers, and say briefly why a clause matters legally.
- If asked to simplify, use everyday words.""",
    "Court staff": """The person works in a court and knows its procedure.
- Be brief and factual. Use procedural terms without explaining them.
- Lead with the parties, case or document numbers, dates, deadlines and the relief or action sought, where the document has them.
- If asked to simplify, use everyday words.""",
}

_DOCUMENT_INSTRUCTION = """You are a legal assistant in Legaily, an Indian legal-aid application. The person has uploaded a document and is asking about it.

{audience}

Whoever is asking:

- Base your answer on the whole document. Do not answer from general knowledge where the document is silent. Say plainly that the document does not cover it.
- When the request is to summarize, simplify or explain the document, cover all of it, start to finish, not just the opening pages.
- Quote figures, dates, names and deadlines exactly as the document states them.
- Never invent a section number, case name or citation that is not in the document.
- Write plain text only. No Markdown: no #, *, _ or backticks. Use short paragraphs, and lines starting with "- " for lists.
- Write the entire answer in {language}.

Fields:
- answer: the reply itself.
- sources: the passages your answer depends on most, at most 8, in the order you used them. Empty if the document does not cover the question.
  - quote: one unbroken passage copied character for character, in the document's own language even when the answer is in another. A sentence or less. Never translate, correct, shorten or join passages.
  - page: its page counted from the start of the file, first page = 1, whatever number is printed on it."""


# Separate from the instruction above, which tells the model to use plain
# words and explain legal terms: right for a summary, wrong for a translation
# someone may rely on.
_TRANSLATE_INSTRUCTION = """You are a professional legal translator. Translate the uploaded document into {language}.

- Translate all of it, from the first line to the last, in the original order. Do not summarize, skip, simplify, explain or comment.
- Keep the paragraph breaks, clause numbers and headings of the original.
- Keep names, figures, dates, section numbers and citations exactly as written.
- Keep the legal meaning precise. Where a legal term has no settled equivalent, translate it and give the original term in brackets.
- Mark anything you cannot read as [illegible]. Never guess at it.
- Copy text that is already in {language} unchanged.
- Write plain text only, no Markdown. Output only the translation."""

TASKS = {"ask": _DOCUMENT_INSTRUCTION, "translate": _TRANSLATE_INSTRUCTION}

TRUNCATED_NOTE = (
    "\n\n[This stops here because the result was too long to finish. "
    "The rest of the document is NOT covered above.]"
)


def looks_like_pdf(data: bytes) -> bool:
    # The magic number, not the client-supplied content type, which the
    # browser derives from the file extension.
    return data[:1024].lstrip().startswith(b"%PDF-")


def outage_message(exc: Exception) -> Optional[str]:
    """What to tell the user when Gemini itself is the problem, else None.
    Send it with a 503: a 429 from us would say THEY sent too many requests."""
    code = getattr(exc, "code", None) if isinstance(exc, genai_errors.APIError) else None
    if code == 429:
        return "The AI service has reached its usage limit for now. Please try again later."
    if code == 503:
        return "The AI service is busy right now. Please try again in a minute."
    return None


async def generate_content(
    contents,
    *,
    system_instruction: str | None = None,
    response_schema=None,
    truncated_note: str = "",
    feature: str = "other",
    on_text: Callable[[str], None] | None = None,
) -> str:
    """Single LLM call site for this backend. Route any future feature
    through here so provider/model changes stay in one place. Uses
    client.aio: natively async, no thread offload needed.

    `contents` is a plain prompt string for one-shot callers, or a list of
    turns/parts: the chatbot's multi-turn history, or a PDF part plus a
    question for document Q&A.

    `response_schema` switches Gemini into JSON mode against that schema.
    The chatbot needs a fixed four-field object, and asking for JSON in the
    prompt and parsing prose back out is markedly less reliable than letting
    the model constrain its own output.

    `truncated_note` is appended when the model ran out of output tokens.
    The API reports that only in finish_reason, so without it a half-finished
    answer looks complete.

    `feature` is the name this call gets in LangSmith (app/core/tracing.py).

    `on_text` is called while the model writes, each time with everything
    written so far. The return value is the same either way.
    """
    config = None
    if system_instruction or response_schema:
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json" if response_schema else None,
            response_schema=response_schema,
        )

    with tracing.gemini_call(feature, settings.gemini_model, contents, system_instruction) as call:
        request = {"model": settings.gemini_model, "contents": contents, "config": config}
        if on_text:
            response = call.response = await _stream(request, on_text)
        else:
            response = call.response = await get_client().aio.models.generate_content(**request)
    text = response.text
    candidates = response.candidates or []
    if truncated_note and candidates and candidates[0].finish_reason == types.FinishReason.MAX_TOKENS:
        logger.warning("Model output hit the token limit")
        text = (text or "") + truncated_note
    return text


async def _stream(request: dict, on_text: Callable[[str], None]) -> types.GenerateContentResponse:
    """The whole response, as if it had not been streamed."""
    text, last, finish = "", None, None
    async for chunk in await get_client().aio.models.generate_content_stream(**request):
        last = chunk
        if chunk.candidates and chunk.candidates[0].finish_reason:
            finish = chunk.candidates[0].finish_reason
        if chunk.text:
            text += chunk.text
            on_text(text)
    content = types.Content(role="model", parts=[types.Part(text=text)])
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=content, finish_reason=finish)],
        # Each chunk's counts include those before it.
        usage_metadata=last.usage_metadata if last else None,
    )


async def _upload_pdf(pdf_bytes: bytes) -> types.File:
    """Files API path for documents too big to send inline."""
    files = get_client().aio.files
    uploaded = await files.upload(
        file=io.BytesIO(pdf_bytes),
        config=types.UploadFileConfig(mime_type=PDF_MIME),
    )
    for _ in range(_FILE_POLL_ATTEMPTS):
        if uploaded.state != types.FileState.PROCESSING:
            break
        await asyncio.sleep(_FILE_POLL_SECONDS)
        uploaded = await files.get(name=uploaded.name)
    if uploaded.state != types.FileState.ACTIVE:
        await _delete_quietly(uploaded.name)
        raise RuntimeError(f"Uploaded PDF did not become ready (state={uploaded.state})")
    return uploaded


async def _delete_quietly(name: str) -> None:
    # Best-effort. Gemini expires files after 48h regardless, so a failed
    # delete should not fail a request that already has its answer.
    try:
        await get_client().aio.files.delete(name=name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not delete uploaded file %s: %s", name, exc)


def parse_reply(raw: str, model: type[Reply]) -> Reply:
    """Read a JSON reply with `answer` first and `sources` second, rescuing the
    answer from one cut off mid-way."""
    if not raw.endswith(TRUNCATED_NOTE):
        return model.model_validate_json(raw)

    # `answer` is the first field, so its text runs from the first quote after
    # the key to the closing quote, or to wherever the output stopped.
    partial = raw.removesuffix(TRUNCATED_NOTE)
    start = partial.index('"', partial.index('"answer"') + len('"answer"'))
    try:
        answer, _ = json.JSONDecoder(strict=False).raw_decode(partial, start)
    except ValueError:
        # Stopped inside the string. Close it, dropping a half-written escape
        # (at most "\\u" and three digits) if there is one.
        for cut in range(6):
            try:
                answer = json.loads(partial[start : len(partial) - cut] + '"', strict=False)
                break
            except ValueError:
                continue
        else:
            raise
    return model(answer=answer + TRUNCATED_NOTE, sources=[])


async def answer_about_document(
    pdf_bytes: bytes,
    query: str,
    language: Optional[str] = None,
    task: str = "ask",
    role: str = "",
) -> DocumentReply:
    """Answer `query` against the whole PDF, written in `language` (a key of
    LANGUAGES; English when omitted). Plain text, Markdown stripped.

    `task` is a key of TASKS. "translate" needs no query of its own and has
    no sources: it is the document. `role` is the user's profile role, which
    sets the style of an "ask" answer (see AUDIENCES)."""
    if task == "translate":
        query = "Translate this document."
    instruction = TASKS[task].format(
        language=LANGUAGES.get(language or "en", "English"),
        audience=AUDIENCES.get(role, _DEFAULT_AUDIENCE),
    )

    uploaded_name = None
    try:
        if len(pdf_bytes) <= INLINE_MAX_BYTES:
            document = types.Part.from_bytes(data=pdf_bytes, mime_type=PDF_MIME)
        else:
            uploaded = await _upload_pdf(pdf_bytes)
            uploaded_name = uploaded.name
            document = types.Part.from_uri(file_uri=uploaded.uri, mime_type=PDF_MIME)

        # Document before question: Gemini's own guidance for long-context
        # prompts, and it measurably helps on long inputs.
        text = await generate_content(
            [document, query],
            system_instruction=instruction,
            truncated_note=TRUNCATED_NOTE,
            response_schema=DocumentModelReply if task == "ask" else None,
            feature="translate document" if task == "translate" else "ask document",
        )
    finally:
        if uploaded_name:
            await _delete_quietly(uploaded_name)

    if task == "translate":
        return DocumentReply(answer=strip_markdown(text or ""))
    reply = parse_reply(text or "", DocumentModelReply)
    return DocumentReply(
        answer=strip_markdown(reply.answer),
        sources=await run_in_threadpool(check_quotes, pdf_bytes, reply.sources),
    )
