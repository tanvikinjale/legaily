"""Gemini call site, and whole-document Q&A for /process_pdf/.

The module name is historical: this used to be a retrieval pipeline
(extract text -> chunk -> embed -> top-4 chunks -> answer). That was the
wrong tool for most of what Doc.AI does. "Summarize the document" against a
30-page agreement summarized the four 1,000-character chunks that happened
to sit nearest the word "summarize", and the user had no way to tell. It
also returned nothing for scanned PDFs, since PyPDF2 only reads a text layer
and many Indian court papers are scans.

Now the PDF itself goes to Gemini, which reads every page (text, layout and
scanned images alike) within its context window. No extraction, chunking or
embedding step remains, so `/process_pdf/` costs one generation call and no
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
import logging
from typing import Optional

from google.genai import types

from app.core.config import settings
from app.core.text import strip_markdown
from app.genai.embeddings import get_client

logger = logging.getLogger(__name__)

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

_DOCUMENT_INSTRUCTION = """You are a legal assistant in Legaily, an Indian legal-aid application. The person has uploaded a document and is asking about it. They may have no legal training.

- Base your answer on the whole document. Do not answer from general knowledge where the document is silent. Say plainly that the document does not cover it.
- When the request is to summarize, simplify or explain the document, cover all of it, start to finish, not just the opening pages.
- Use plain, everyday words. Explain any legal term in brackets the first time you use it.
- Quote figures, dates, names and deadlines exactly as the document states them.
- Never invent a section number, case name or citation that is not in the document.
- Write plain text only. No Markdown: no #, *, _ or backticks. Use short paragraphs, and lines starting with "- " for lists.
- Write the entire answer in {language}."""


def looks_like_pdf(data: bytes) -> bool:
    # The magic number, not the client-supplied content type, which the
    # browser derives from the file extension.
    return data[:1024].lstrip().startswith(b"%PDF-")


async def generate_content(
    contents,
    *,
    system_instruction: str | None = None,
    response_schema=None,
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
    """
    config = None
    if system_instruction or response_schema:
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json" if response_schema else None,
            response_schema=response_schema,
        )

    response = await get_client().aio.models.generate_content(
        model=settings.gemini_model,
        contents=contents,
        config=config,
    )
    return response.text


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


async def answer_about_document(
    pdf_bytes: bytes, query: str, language: Optional[str] = None
) -> str:
    """Answer `query` against the whole PDF, written in `language` (a key of
    LANGUAGES; English when omitted). Plain text, Markdown stripped."""
    instruction = _DOCUMENT_INSTRUCTION.format(language=LANGUAGES.get(language or "en", "English"))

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
        text = await generate_content([document, query], system_instruction=instruction)
    finally:
        if uploaded_name:
            await _delete_quietly(uploaded_name)

    return strip_markdown(text or "")
