"""RAG pipeline for /process_pdf/.

Rewritten (see CLAUDE.md) to drop FAISS + langchain-community and to use the
Gemini SDK's native async client. Same extract -> chunk -> retrieve ->
generate shape and the same prompt as before; the retrieval mechanics
underneath changed:

  * FAISS index build per request -> one numpy matmul. For a PDF that
    chunks into tens of pieces, building a FAISS index cost more than the
    brute-force search it was accelerating.
  * Re-embedding the same PDF on every question -> content-hash cache, so
    asking a second question about an already-uploaded document skips the
    extract/chunk/embed work entirely and only pays for generation. This is
    the common case in the UI (Docai.jsx/Translate.jsx let you hit
    summarize, then simplify, then ask, all against one upload).
  * Blocking client calls -> client.aio, so the event loop is never held.
"""
import hashlib
import io
from collections import OrderedDict
from typing import List, Tuple

import numpy as np
from google import genai
from google.genai import types
from langchain_text_splitters import RecursiveCharacterTextSplitter
from PyPDF2 import PdfReader

from app.core.config import settings
from app.genai.embeddings import TASK_DOCUMENT, aembed_query, aembed_texts, get_client, top_k

# Bounded so a long-running process can't accumulate every PDF it has ever
# seen. Small because each entry holds a chunk list plus its embedding
# matrix; 8 documents is well beyond a single user's working set.
_CACHE_MAX = 8
_cache: "OrderedDict[str, Tuple[List[str], np.ndarray]]" = OrderedDict()

_splitter = RecursiveCharacterTextSplitter(
    separators=["\n\n", "\n", ".", "!", "?"],
    chunk_size=1000,
    chunk_overlap=200,
    length_function=len,
)


def extract_and_chunk(pdf_bytes: bytes) -> List[str]:
    """Synchronous and CPU-bound — callers on the request path must offload
    this (see app/genai/router.py), it is not safe to await directly."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    raw_text = ""
    for page in reader.pages:
        text = page.extract_text()
        if text:
            raw_text += text
    return _splitter.split_text(raw_text)


async def _chunks_and_embeddings(pdf_bytes: bytes, chunks: List[str]) -> Tuple[List[str], np.ndarray]:
    key = hashlib.sha256(pdf_bytes).hexdigest()
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    matrix = await aembed_texts(chunks, task_type=TASK_DOCUMENT)
    _cache[key] = (chunks, matrix)
    while len(_cache) > _CACHE_MAX:
        _cache.popitem(last=False)
    return _cache[key]


def is_cached(pdf_bytes: bytes) -> bool:
    return hashlib.sha256(pdf_bytes).hexdigest() in _cache


async def generate_content(
    contents,
    *,
    system_instruction: str | None = None,
    response_schema=None,
) -> str:
    """Single LLM call site for this backend — route any future feature
    through here so provider/model changes stay in one place. Uses
    client.aio: natively async, no thread offload needed.

    `contents` is a plain prompt string for one-shot callers, or the SDK's
    list-of-turns form for the chatbot's multi-turn history.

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


async def generate_answer(pdf_bytes: bytes, query: str, chunks: List[str], k: int = 4) -> str:
    """Retrieve the chunks most relevant to `query` and answer from them.

    `chunks` is passed in (rather than extracted here) so the caller can do
    the blocking extract/chunk step in a worker thread — see router.
    """
    chunks, matrix = await _chunks_and_embeddings(pdf_bytes, chunks)
    query_vector = await aembed_query(query)
    selected = [chunks[i] for i in top_k(query_vector, matrix, k)]

    # Prompt text preserved verbatim from the original implementation.
    context = "You are a lawyer and provide assistance with legal questions."
    document_context = "\n\n".join(selected)
    prompt = (
        f"Context: {context}\n\n"
        f"Relevant documents:\n{document_context}\n\n"
        f"Question: {query}\n\n"
        f"Please provide a detailed answer based on the given documents."
    )
    return await generate_content(prompt)
