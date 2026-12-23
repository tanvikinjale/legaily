"""GenAI endpoints — /ask and /process_pdf/.

Request/response shapes preserved exactly, INCLUDING that this file — unlike
app/auth, app/documents, app/drafts — never used the old Node backend's
{"error": ...} convention: the original FastAPI backend used FastAPI's
default HTTPException {"detail": ...} shape throughout, and continues to
here, on purpose.

Concurrency: every Gemini call is natively async (client.aio), and
/process_pdf/ no longer parses the PDF locally (Gemini reads it), so nothing
here needs a thread offload. That used to matter: a blocking PyPDF2 or
deep-translator call on the event loop took the whole server down during
live testing. Keep anything new that blocks off the loop.
"""
import logging
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from google.genai import errors as genai_errors

from app.core.guards import RateLimitDetail
from app.genai import chatbot
from app.genai.case_search import search_cases
from app.genai.rag import LANGUAGES, MAX_PDF_BYTES, answer_about_document, looks_like_pdf
from app.genai.schemas import ChatReply, ChatRequest, QueryModel

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/ask", dependencies=[RateLimitDetail])
async def ask(query: QueryModel):
    if not query.query:
        raise HTTPException(status_code=400, detail="No query provided")
    # `found` (IK's total match count) and `pagenum` were added alongside
    # pagination — the original shape was {"cases": [...]} alone. Which
    # source answered is still reported per-case, not as a top-level key.
    try:
        cases, found = await search_cases(
            query.query,
            doctypes=query.doctypes,
            fromdate=query.fromdate,
            todate=query.todate,
            pagenum=query.pagenum,
        )
    except RuntimeError as exc:
        # Both sources are unavailable: no Indian Kanoon token (or it
        # failed) AND the local fallback's embeddings artifact is missing.
        # Worth a specific 503 naming both fixes — the generic 500 handler
        # would swallow the message and leave you guessing which half broke.
        logger.error("Case search unavailable: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=(
                "Case search is unavailable. Set INDIAN_KANOON_API_TOKEN to use "
                f"live search, or build the offline fallback: {exc}"
            ),
        ) from exc

    return {"cases": cases, "found": found, "pagenum": query.pagenum}


@router.post("/chatbot", response_model=ChatReply, dependencies=[RateLimitDetail])
async def chat(payload: ChatRequest):
    """General legal guidance. Costs one Gemini call — no Indian Kanoon
    lookup, so nothing is charged to the prepaid balance.

    Rate limited like the other GenAI routes: the Gemini free tier is shared
    with /process_pdf/, so an unthrottled chat loop would starve document
    Q&A as well as itself.
    """
    if not payload.user_message.strip():
        raise HTTPException(status_code=400, detail="No message provided")

    try:
        return await chatbot.answer(payload.user_message, payload.history)
    except Exception as exc:
        logger.error(f"Chatbot error: {exc}")
        raise HTTPException(
            status_code=502, detail="The assistant is unavailable right now."
        ) from exc


@router.post("/process_pdf/", dependencies=[RateLimitDetail])
async def process_pdf(
    file: UploadFile = File(...),
    query: str = Form(...),
    translation_language: Optional[str] = Form(None),
):
    """Answer a question about the WHOLE uploaded PDF (see app/genai/rag.py).

    `translation_language` no longer means "answer in English, then pass it
    through deep-translator". Gemini writes the answer in that language
    directly. The old path translated an answer that had only ever seen four
    chunks, and deep-translator rejects text over 5,000 characters, which a
    whole-document answer routinely exceeds. The response keeps both keys so
    callers reading either one keep working: with a language, `answer` and
    `translated_answer` are the same text.

    Rate limited like the other Gemini routes. It was the only one that
    wasn't, and it now sends whole documents.
    """
    # Validation sits outside the catch-all below, which would otherwise
    # turn these 4xx answers into a generic 500.
    language = (translation_language or "").strip() or None
    if language and language not in LANGUAGES:
        raise HTTPException(status_code=400, detail=f"Unsupported translation_language: {language}")
    if not query.strip():
        raise HTTPException(status_code=400, detail="No query provided")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(contents) > MAX_PDF_BYTES:
        raise HTTPException(
            status_code=413, detail="That file is larger than 40 MB. Please upload a smaller PDF."
        )
    if not looks_like_pdf(contents):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    try:
        answer = await answer_about_document(contents, query, language)
    except genai_errors.ClientError as exc:
        # A 400 from Gemini on a well-formed request means it couldn't read
        # the document: damaged, encrypted, or past the 1,000-page limit.
        if exc.code == 400:
            logger.warning("Gemini rejected an uploaded PDF: %s", exc)
            raise HTTPException(
                status_code=422,
                detail=(
                    "This PDF couldn't be read. It may be password-protected, "
                    "damaged, or over 1,000 pages."
                ),
            ) from exc
        logger.error(f"Error processing request: {exc}")
        raise HTTPException(status_code=500, detail="Internal Server Error") from exc
    except Exception as e:
        logger.error(f"Error processing request: {e}")
        raise HTTPException(status_code=500, detail="Internal Server Error") from e

    if language:
        return JSONResponse(content={"answer": answer, "translated_answer": answer})
    return JSONResponse(content={"answer": answer})
