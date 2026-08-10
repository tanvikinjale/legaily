"""Judgment reading, plain-language explanation, and saved cases.

Three distinct concerns behind one resource:
  * fetch_case      — Indian Kanoon /doc/ (Rs 0.20 a call, LRU-cached there)
  * explain_case    — one Gemini generation call, cached by (tid, language)
  * save/list/delete — Firestore, per user

WHY THE EXPLANATION IS NOT RAG: app/genai/rag.generate_answer keys its
chunk+embedding cache on PDF *bytes*, and a judgment here is text we already
hold. Chunking and embedding one document to then answer "explain this"
would cost an embedding round-trip to answer a question whose context is the
whole document anyway. A single long-context call through
rag.generate_content — which its own docstring nominates as the one LLM call
site for exactly this kind of feature — is simpler and cheaper.
"""
import logging
from collections import OrderedDict
from typing import List, Optional, Tuple

from deep_translator import GoogleTranslator
from fastapi.concurrency import run_in_threadpool

from app.core.errors import ApiError
from app.core.firebase import get_firestore_client
from app.core.text import strip_markdown
from app.genai import kanoon
from app.genai.rag import generate_content

logger = logging.getLogger(__name__)

# Gemini's context window is far larger than this, but judgments run to
# hundreds of KB and the tail of a long judgment adds little to a
# plain-language summary. Truncation is REPORTED to the caller rather than
# silent — a summary of two-thirds of a judgment shouldn't look complete.
MAX_EXPLAIN_CHARS = 60_000

# Keyed by tid alone, not (tid, language): the Gemini call is the expensive
# part and it always produces English, which is then translated per request.
# Caching the translation too would multiply entries to save a free call.
_EXPLAIN_CACHE_MAX = 32
_explain_cache: "OrderedDict[str, Tuple[str, bool]]" = OrderedDict()

_PROMPT = """You are helping a member of the public in India understand a court judgment. They may not have any legal training.

Explain the judgment below in plain language. Cover:
1. What the dispute was about, in one or two sentences.
2. What the court decided.
3. What reasoning the court gave.
4. Who this outcome affects and how.

Rules:
- Use everyday words. Where a legal term is unavoidable, explain it in brackets the first time.
- Do not invent facts, sections, or citations that are not in the text below.
- If the text is unclear or incomplete, say so rather than guessing.
- Do not give advice about the reader's own situation.
- Write plain text only. No Markdown: no #, *, _ or backticks. Put each
  numbered heading on its own line as "1. What the dispute was about".

Judgment:
{text}
"""


async def fetch_case(tid: str) -> dict:
    """Full judgment from Indian Kanoon. Costs Rs 0.20 per uncached call."""
    if not kanoon.is_configured():
        # No local equivalent to fall back to — the offline dataset holds
        # headnotes, not full judgment text.
        raise ApiError(503, "Live case lookup is unavailable: no Indian Kanoon token configured.")
    try:
        return await kanoon.fetch_doc(tid)
    except kanoon.KanoonBudgetError as exc:
        # Distinct from a generic upstream failure: nothing is broken and
        # retrying now won't help, so say so rather than "try again".
        # Checked before KanoonError — it's a subclass.
        logger.warning("Daily cap reached; refusing judgment fetch for %s", tid)
        raise ApiError(
            503,
            "Today's Indian Kanoon usage limit has been reached. "
            "Judgment lookups will work again tomorrow.",
        ) from exc
    except kanoon.KanoonError as exc:
        logger.warning("Indian Kanoon document fetch failed for %s: %s", tid, exc)
        raise ApiError(502, "Could not fetch this judgment from Indian Kanoon.") from exc


async def explain_case(tid: str, translation_language: Optional[str] = None) -> dict:
    """Plain-language explanation of a judgment, optionally translated."""
    case = await fetch_case(tid)
    text = case.get("text") or ""
    if not text.strip():
        raise ApiError(422, "This judgment has no readable text to explain.")

    key = str(tid)
    if key in _explain_cache:
        _explain_cache.move_to_end(key)
        explanation, truncated = _explain_cache[key]
    else:
        truncated = len(text) > MAX_EXPLAIN_CHARS
        try:
            raw = await generate_content(_PROMPT.format(text=text[:MAX_EXPLAIN_CHARS]))
            explanation = strip_markdown(raw)
        except Exception as exc:
            logger.error("Gemini explanation failed for %s: %s", tid, exc)
            raise ApiError(502, "Could not generate an explanation right now.") from exc

        _explain_cache[key] = (explanation, truncated)
        while len(_explain_cache) > _EXPLAIN_CACHE_MAX:
            _explain_cache.popitem(last=False)

    result = {"explanation": explanation, "truncated": truncated}

    if translation_language:
        # deep-translator is synchronous network I/O — same run_in_threadpool
        # treatment /process_pdf/ gives it, for the same reason.
        try:
            result["translated_explanation"] = await run_in_threadpool(
                GoogleTranslator(source="auto", target=translation_language).translate,
                explanation,
            )
        except Exception as exc:
            # Losing the translation shouldn't lose the explanation.
            logger.error("Translation of explanation failed for %s: %s", tid, exc)

    return result


# --- Saved cases -----------------------------------------------------------
#
# CAVEAT: userId arrives from the frontend's localStorage and is NOT verified
# server-side, so any caller can read or write any user's saved cases by
# passing their id. That matches how /api/pdf/* and /api/drafts/* already
# work — this is not a new hole, but saved cases are the app's first
# user-owned list, so it's worth stating plainly. Closing it means verifying
# a Firebase ID token per request (app/auth/service.py already has the
# machinery) and is a deliberate follow-up, not an oversight.


def _collection(user_id: str):
    """A subcollection per user — deliberately NOT the
    `.document(user_id).set({...})` shape app/drafts/service.save_draft uses,
    which overwrites the user's whole document on every write."""
    return get_firestore_client().collection("saved_cases").document(user_id).collection("cases")


def save_case(user_id: str, case: dict) -> None:
    if not user_id or not case.get("case_id"):
        raise ApiError(400, "User ID and case ID are required.")
    try:
        # Keyed by case_id so saving the same case twice is idempotent
        # rather than creating duplicates.
        _collection(user_id).document(str(case["case_id"])).set(case)
    except Exception as exc:
        logger.error("Saving case failed for %s: %s", user_id, exc)
        raise ApiError(500, "Error saving case") from exc


def list_saved_cases(user_id: str) -> List[dict]:
    if not user_id:
        raise ApiError(400, "User ID is required.")
    try:
        return [doc.to_dict() for doc in _collection(user_id).stream()]
    except Exception as exc:
        logger.error("Listing saved cases failed for %s: %s", user_id, exc)
        raise ApiError(500, "Error listing saved cases") from exc


def delete_saved_case(user_id: str, case_id: str) -> None:
    if not user_id or not case_id:
        raise ApiError(400, "User ID and case ID are required.")
    try:
        _collection(user_id).document(str(case_id)).delete()
    except Exception as exc:
        logger.error("Deleting saved case failed for %s: %s", user_id, exc)
        raise ApiError(500, "Error deleting saved case") from exc
