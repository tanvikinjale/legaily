"""GenAI endpoints — /ask and /process_pdf/.

Request/response shapes preserved exactly, INCLUDING that this file — unlike
app/auth, app/documents, app/drafts — never used the old Node backend's
{"error": ...} convention: the original FastAPI backend used FastAPI's
default HTTPException {"detail": ...} shape throughout, and continues to
here, on purpose.

Concurrency: the Gemini calls underneath are natively async now
(client.aio), so nothing here needs a thread offload for them. The two
genuinely blocking steps still do:
  * extract_and_chunk  — PyPDF2 parsing, CPU-bound
  * GoogleTranslator   — deep-translator is synchronous network I/O
Both go through run_in_threadpool so one slow request can't freeze the
event loop for everyone — the failure mode that took the whole server down
during live testing.
"""
import logging
from typing import Optional

from deep_translator import GoogleTranslator
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app.core.guards import RateLimitDetail
from app.genai import chatbot
from app.genai.case_search import search_cases
from app.genai.rag import extract_and_chunk, generate_answer, is_cached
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


@router.post("/process_pdf/")
async def process_pdf(
    file: UploadFile = File(...),
    query: str = Form(...),
    translation_language: Optional[str] = Form(None),
):
    try:
        contents = await file.read()

        # Skip the CPU-bound parse entirely when this exact document is
        # already embedded and cached — the common case when the UI fires
        # summarize/simplify/ask against one upload in sequence.
        chunks = [] if is_cached(contents) else await run_in_threadpool(extract_and_chunk, contents)
        answer = await generate_answer(contents, query, chunks)

        if translation_language:
            try:
                translated_answer = await run_in_threadpool(
                    GoogleTranslator(source="auto", target=translation_language).translate, answer
                )
                return JSONResponse(content={"answer": answer, "translated_answer": translated_answer})
            except Exception as e:
                logger.error(f"Translation error: {e}")
                return JSONResponse(content={"answer": answer, "error": str(e)})

        return JSONResponse(content={"answer": answer})
    except Exception as e:
        logger.error(f"Error processing request: {e}")
        raise HTTPException(status_code=500, detail="Internal Server Error")
