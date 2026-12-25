"""/ask case search — live Indian Kanoon, falling back to the local dataset.

Indian Kanoon (app/genai/kanoon.py) is the primary source now: High Courts,
tribunals and decades of history, versus the local indian_court_cases.json's
1,110 Supreme Court judgments from 2024 onward. The local path is kept as an
automatic fallback for the two states where the live one can't serve:
  * no INDIAN_KANOON_API_TOKEN configured yet, and
  * Indian Kanoon erroring — bad token, spent prepaid balance, timeout.
Both paths return the same case shape, so callers never branch on which one
answered (each case carries a `source` field for the UI's attribution line).

Everything below the dispatcher is the local semantic search, unchanged.

Rewritten to drop sentence-transformers/torch/transformers/NLTK entirely
(see CLAUDE.md). Previously this loaded a ~250MB distilbert model and
re-embedded all 10,000 cases on every process start; now it np.loads a
precomputed matrix and makes exactly one Gemini API call per query.

Two deliberate behavior changes, both improvements rather than ports:
  * The NLTK preprocessing (lowercase/tokenize/stopword-strip/lemmatize)
    is GONE. That pipeline was built for bag-of-words-era models; modern
    embedding models are trained on natural text and lemmatized,
    stopword-stripped input measurably degrades them.
  * Query and documents now use the asymmetric RETRIEVAL_QUERY /
    RETRIEVAL_DOCUMENT task types rather than embedding both sides
    identically.
Both change *result ordering* (for the better), not the response shape.
"""
import json
import logging
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

from app.genai import kanoon
from app.genai.embeddings import aembed_query, top_k

logger = logging.getLogger(__name__)

_ROOT = Path(__file__).resolve().parents[2]
_CASES_PATH = _ROOT / "indian_court_cases.json"
_EMBEDDINGS_PATH = _ROOT / "case_embeddings.npy"


class SearchLimitReached(RuntimeError):
    """The daily cap on paid searches is spent and there is no local data to
    fall back to. Retrying today won't help, so callers should say so."""


_cases: Optional[list] = None
_matrix: Optional[np.ndarray] = None


def case_text(case: dict) -> str:
    """Must stay identical to scripts/precompute_case_embeddings.py's version."""
    return f"{case['case_title']} {case['description']}"


def _load() -> tuple[list, np.ndarray]:
    """Lazily load cases + precomputed embeddings. Cheap (a ~30MB np.load),
    unlike the model download this replaced — but still lazy so that
    importing this module stays free for the test suite."""
    global _cases, _matrix
    if _cases is None or _matrix is None:
        if not _EMBEDDINGS_PATH.exists():
            raise RuntimeError(
                f"{_EMBEDDINGS_PATH.name} not found — run "
                "`python -m scripts.precompute_case_embeddings` from "
                "legaily-backend-fastapi/ to build it."
            )
        # encoding is explicit: real judgment text contains non-ASCII (curly
        # quotes, ₹, diacritics in party names) and Path.read_text() defaults
        # to the locale codec — cp1252 on Windows, which raises on those.
        cases = json.loads(_CASES_PATH.read_text(encoding="utf-8"))["cases"]
        matrix = np.load(_EMBEDDINGS_PATH)
        if matrix.shape[0] != len(cases):
            raise RuntimeError(
                f"case_embeddings.npy has {matrix.shape[0]} rows but "
                f"indian_court_cases.json has {len(cases)} cases — the "
                "embeddings are stale, re-run the precompute script."
            )
        _cases, _matrix = cases, matrix
    return _cases, _matrix


async def search_cases(
    query: str,
    *,
    doctypes: Optional[str] = None,
    fromdate: Optional[str] = None,
    todate: Optional[str] = None,
    pagenum: int = 0,
    k: int = 5,
) -> Tuple[List[dict], int]:
    """Live Indian Kanoon search, falling back to the local dataset.

    Returns (cases, found) — `found` is the total match count, for the UI's
    "showing 10 of N" and to decide whether another page exists.

    The court/date filters and pagination only mean anything to Indian
    Kanoon — the local dataset is Supreme Court 2024+ in its entirety, so
    there is nothing to filter down to and only one page of top-k results.
    A fallback response therefore ignores them; the UI says so via each
    case's `source`.
    """
    limit_reached = False
    if kanoon.is_configured():
        try:
            return await kanoon.search(
                query,
                doctypes=doctypes,
                fromdate=fromdate,
                todate=todate,
                pagenum=pagenum,
            )
        except kanoon.KanoonError as exc:
            # Degrade rather than fail: a spent balance, a bad token, or the
            # local daily cap (KanoonBudgetError, a subclass) shouldn't take
            # case search down entirely — the offline dataset still answers.
            logger.warning("Indian Kanoon search failed, using local dataset: %s", exc)
            limit_reached = isinstance(exc, kanoon.KanoonBudgetError)

    if pagenum > 0:
        # The local path has no second page — returning its top-k again
        # would silently duplicate results under a "Load more" button.
        return [], 0

    try:
        cases = await search_local_cases(query, k)
    except RuntimeError as exc:
        if limit_reached:
            raise SearchLimitReached(str(exc)) from exc
        raise
    return cases, len(cases)


async def search_local_cases(query: str, k: int = 5) -> List[dict]:
    """Semantic search over the bundled dataset — the original /ask path."""
    cases, matrix = _load()
    query_vector = await aembed_query(query)
    # source lets the UI tell the user these are offline Supreme Court
    # results, not a silent downgrade. Copied, not mutated in place: _cases
    # is a module-level cache reused across requests.
    return [{**cases[i], "source": "local"} for i in top_k(query_vector, matrix, k)]
