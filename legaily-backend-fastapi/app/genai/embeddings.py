"""Gemini embedding helpers — the single place embeddings are produced.

Replaces the previous split approach (a local sentence-transformers/torch
model for /ask, LangChain's FAISS+GeminiEmbeddings for /process_pdf/) with
one Gemini-backed path for both. See CLAUDE.md's "GenAI pipeline" section.

Facts below were verified against the live API, not assumed:
  * gemini-embedding-001 is the current model — text-embedding-004 (the
    previous default) now 404s and is not in models.list() at all.
  * embed_content accepts at most 100 contents per request (400 above that),
    and the free tier starts returning 429 around 100 — hence MAX_BATCH=50.
  * MRL-truncated output (output_dimensionality < 3072) comes back
    UNNORMALIZED — a 768-dim vector measured norm 0.59. Only the full
    3072-dim output is pre-normalized. Hence _normalize() is mandatory.
"""
import asyncio
import time
from typing import List, Sequence

import numpy as np
from google import genai
from google.genai import types

from app.core.config import settings

# API hard limit is 100 contents/request; 50 stays under free-tier 429s.
MAX_BATCH = 50

TASK_DOCUMENT = "RETRIEVAL_DOCUMENT"
TASK_QUERY = "RETRIEVAL_QUERY"

_client: genai.Client | None = None


def get_client() -> genai.Client:
    """Lazily construct the Gemini client — importing this module must not
    require GEMINI_API_KEY (the mocked test suite imports it freely)."""
    global _client
    if _client is None:
        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY environment variable is not set")
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


def _config(task_type: str) -> types.EmbedContentConfig:
    return types.EmbedContentConfig(
        task_type=task_type,
        output_dimensionality=settings.gemini_embedding_dimensions,
    )


def normalize(matrix: np.ndarray) -> np.ndarray:
    """L2-normalize rows so cosine similarity reduces to a plain dot product.

    Mandatory for MRL-truncated embeddings (see module docstring) — skipping
    it silently corrupts every similarity score rather than erroring.
    """
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


def _to_matrix(embeddings) -> np.ndarray:
    return normalize(np.array([e.values for e in embeddings], dtype=np.float32))


def is_transient(exc: Exception) -> bool:
    """Rate limits and upstream hiccups are worth retrying; a 400/404 (bad
    model name, oversized batch) is not — retrying those just wastes time
    and hides the real error."""
    text = str(exc)
    return "429" in text or "RESOURCE_EXHAUSTED" in text or "503" in text or "UNAVAILABLE" in text


def embed_texts(texts: Sequence[str], task_type: str = TASK_DOCUMENT, *, max_retries: int = 6) -> np.ndarray:
    """Synchronous batch embed. Used by the offline precompute script and by
    any caller already running off the event loop. Returns an
    (len(texts), dim) L2-normalized float32 matrix.

    Retries on transient/rate-limit errors with exponential backoff, since
    the free tier 429s readily at these batch sizes.
    """
    client = get_client()
    out: List[np.ndarray] = []
    for start in range(0, len(texts), MAX_BATCH):
        batch = list(texts[start : start + MAX_BATCH])
        delay = 2.0
        for attempt in range(max_retries):
            try:
                result = client.models.embed_content(
                    model=settings.gemini_embedding_model, contents=batch, config=_config(task_type)
                )
                out.append(_to_matrix(result.embeddings))
                break
            except Exception as exc:
                if not is_transient(exc) or attempt == max_retries - 1:
                    raise
                time.sleep(delay)
                delay = min(delay * 2, 60.0)
    return np.vstack(out) if out else np.zeros((0, settings.gemini_embedding_dimensions), dtype=np.float32)


async def aembed_texts(
    texts: Sequence[str], task_type: str = TASK_DOCUMENT, *, max_retries: int = 3
) -> np.ndarray:
    """Native-async batch embed (client.aio) — used on the request path so
    the event loop is never blocked. No manual thread offloading needed.

    Retries transient failures, but with a much tighter budget than the
    offline path: a user is waiting on this. Sustained quota exhaustion
    (e.g. the free tier's 100 embed-requests/minute, which the precompute
    script can saturate on its own) will still surface as a 500 rather than
    hanging the request for a minute — that is the intended tradeoff.
    """
    client = get_client()
    out: List[np.ndarray] = []
    for start in range(0, len(texts), MAX_BATCH):
        batch = list(texts[start : start + MAX_BATCH])
        delay = 1.5
        for attempt in range(max_retries):
            try:
                result = await client.aio.models.embed_content(
                    model=settings.gemini_embedding_model, contents=batch, config=_config(task_type)
                )
                out.append(_to_matrix(result.embeddings))
                break
            except Exception as exc:
                if not is_transient(exc) or attempt == max_retries - 1:
                    raise
                await asyncio.sleep(delay)
                delay *= 2
    return np.vstack(out) if out else np.zeros((0, settings.gemini_embedding_dimensions), dtype=np.float32)


async def aembed_query(text: str) -> np.ndarray:
    """Embed a single search query. Uses RETRIEVAL_QUERY, which is the
    asymmetric counterpart to the RETRIEVAL_DOCUMENT task type used for
    indexed content — this pairing is what the model is trained for and
    measurably beats embedding both sides identically."""
    matrix = await aembed_texts([text], task_type=TASK_QUERY)
    return matrix[0]


def top_k(query_vector: np.ndarray, matrix: np.ndarray, k: int) -> List[int]:
    """Indices of the k most similar rows. Both sides are already
    L2-normalized, so the dot product IS cosine similarity — no torch, no
    FAISS index build, just one matmul."""
    if matrix.shape[0] == 0:
        return []
    scores = matrix @ query_vector
    k = min(k, scores.shape[0])
    # argpartition for the top-k, then sort just those — O(n) instead of
    # sorting all 10k scores.
    idx = np.argpartition(-scores, k - 1)[:k]
    return idx[np.argsort(-scores[idx])].tolist()
