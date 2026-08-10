# FastAPI backend inventory (`legaily-backend-fastapi/`)

Documentation only — no code was changed to produce this. Reflects the backend's state **after** this session's OpenAI→Gemini migration (see `CLAUDE.md`). Written to support the target-state goal of consolidating `legaily-backend-node` into this backend.

**Scope**: single file, `legaily-backend-fastapi/main.py`, read in full. Confirmed by grepping the whole file for `jwt|JWT|Authorization|Bearer|verify_id_token|Depends|api_key|X-API-Key|Header(|Security(`: the only match is the `GEMINI_API_KEY` env-var lookup used to build the *outbound* Gemini client — nothing checks *inbound* requests. `requirements.txt` has no auth-capable package either (no `PyJWT`, no `firebase-admin`, no `python-jose`).

## App setup

- CORS: wide open — `allow_origins=["*"]`, `allow_credentials=True`, `allow_methods=["*"]`, `allow_headers=["*"]`.
- No router/prefix — both endpoints are defined directly on the single `app` instance.
- Startup-time work (blocking, happens on import): downloads NLTK corpora (`punkt`, `stopwords`, `wordnet`), loads a `sentence-transformers` model, loads `indian_court_cases.json` and embeds every case once.

## Endpoint inventory

| Method | Path | Request | Response | Purpose |
|---|---|---|---|---|
| POST | `/ask` | JSON `{ query: string }` | `{ cases: [...] }` (top 5) | Semantic search over the local static case dataset — no generation involved. |
| POST | `/process_pdf/` | multipart form: `file` (PDF), `query` (string), `translation_language` (optional string) | `{ answer }`, or `{ answer, translated_answer }` if translation requested, or `{ answer, error }` if translation fails | Extracts + chunks the PDF, retrieves relevant chunks (RAG), generates an answer via Gemini, optionally translates it. Backs translation, summarization, simplification, and Q&A on the frontend — see `CLAUDE.md`'s Features section; those are all this one endpoint called with different canned `query` strings. |

## GenAI pipeline structure (`/process_pdf/`)

1. **Extraction** — `PyPDF2.PdfReader`, concatenates `extract_text()` from every page.
2. **Chunking** — `langchain.text_splitter.RecursiveCharacterTextSplitter`: separators `["\n\n", "\n", ".", "!", "?"]`, `chunk_size=1000`, `chunk_overlap=200`.
3. **Embeddings / vector store (RAG)**:
   - `GeminiEmbeddings` — a small custom class (subclasses `langchain.embeddings.base.Embeddings`) added during this session's migration; wraps `gemini_client.models.embed_content(model=GEMINI_EMBEDDING_MODEL, contents=...)`. Model defaults to `text-embedding-004`, overridable via the `GEMINI_EMBEDDING_MODEL` env var.
   - **FAISS** (`langchain_community.vectorstores.FAISS.from_texts(texts, embeddings)`) — built fresh **per request**, in memory only. No persistence, no caching between requests — every PDF upload re-embeds and re-indexes from scratch.
   - Retrieval: `document_search.similarity_search(query)` — default top-k, no explicit `k` override, no re-ranking.
4. **Generation** — single call site, the `generate_content(prompt: str) -> str` helper: `gemini_client.models.generate_content(model=GEMINI_MODEL, contents=prompt)`. Model defaults to `gemini-2.5-flash`, overridable via `GEMINI_MODEL`. This is the **only** place an LLM is called anywhere in the file — any future feature (chatbot, summary, etc.) should route through it.
5. **Prompt template** — inline string, not a separate template file/class:
   ```
   Context: You are a lawyer and provide assistance with legal questions.

   Relevant documents:
   {joined text of the retrieved chunks}

   Question: {query}

   Please provide a detailed answer based on the given documents.
   ```
   Stateless — no conversation history or memory is carried between requests; each `/process_pdf/` call is self-contained (the `query` field is what varies for translate/summarize/simplify/Q&A, per the Features doc in `CLAUDE.md`).
6. **Post-processing (optional)** — `deep-translator`'s `GoogleTranslator(source='auto', target=translation_language)` translates the generated answer. This is a separate, unofficial Google Translate wrapper — not part of the RAG/LLM step, no API key.

## `/ask` retrieval pipeline (separate from the above — not RAG, not generative)

1. Preprocess the query with NLTK: lowercase + tokenize (`word_tokenize`), drop non-alphanumeric tokens, drop stopwords, lemmatize (`WordNetLemmatizer`).
2. Embed the preprocessed query with a local `sentence-transformers` model (`sentence-transformers/distilbert-base-nli-stsb-mean-tokens`), loaded once at startup.
3. Compute cosine similarity (`sentence_transformers.util.pytorch_cos_sim`) against embeddings of every case in `indian_court_cases.json` (also computed once at startup, held in memory for the process lifetime).
4. Return the top-5 matching case records verbatim (no LLM-generated summary/explanation — raw dataset records only).

No vector database is used here (plain in-memory tensor comparison), and no LLM call is involved at all.

## Indian Kanoon integration: none exists

Zero references to "kanoon" anywhere in `main.py` or the rest of the repo (repo-wide grep, confirmed both in this pass and in the earlier `CLAUDE.md` review). `/ask` only searches the bundled static `indian_court_cases.json` file — there is no outbound HTTP call to Indian Kanoon's website or API, no scraper, no API key or credential for it, and no code path that could reach it. If "Indian Kanoon integration" is a planned feature, it does not exist yet in any form (not even a stub) — it would need to be built from scratch.

## Auth assumptions

**This backend has no authentication or authorization of its own, and it does not trust or verify anything issued by the Node backend.**

- No `Authorization`/Bearer-token check, no API-key check, no cookie/session check on either endpoint.
- No Firebase Admin SDK (or any Firebase package) is even installed here, so it has no way to verify a Firebase ID token even if the frontend sent one.
- There is nothing to trust from the Node backend anyway: per `migration/node-backend-inventory.md`, the Node backend doesn't issue JWTs or any other verifiable token — its "auth" is just returning a Firebase user object that the frontend stores in `localStorage`.
- Net effect: `/ask` and `/process_pdf/` are both **fully open** — any caller can hit them directly (uploading arbitrary PDFs, consuming Gemini API quota) with no identity check at all.
- CORS being `allow_origins=["*"]` combined with `allow_credentials=True` is also a technically-invalid combination per the CORS spec (browsers reject wildcard-origin + credentials) — noted here since it's adjacent to the auth story, not fixed in this pass.

## External service calls

- **Google Gemini** (`google-genai` SDK) — all generation and embedding calls, via `gemini_client`. Requires `GEMINI_API_KEY` (no fallback; app fails to start without it).
- **Google Translate** (via `deep-translator`'s `GoogleTranslator`) — unofficial wrapper, no API key, used only for the optional answer-translation step.
- **sentence-transformers / NLTK** — both run fully locally (model + corpora downloaded once, then in-process); no outbound API calls, no key required.

## Environment variables referenced

`GEMINI_API_KEY` (required, no hardcoded fallback — raises `ValueError` at startup if unset), `GEMINI_MODEL` (optional, default `gemini-2.5-flash`), `GEMINI_EMBEDDING_MODEL` (optional, default `text-embedding-004`). Loaded from a local `.env` via `python-dotenv` if present (see `.env.example`).

## Notes for the single-backend consolidation

Informational only — not a task list to act on now:

- Merging with the Node backend's user accounts means this service needs an auth layer added from nothing — there's no existing pattern here to extend, and nothing to trust from Node either (see "Auth assumptions").
- CORS is currently wide open; consolidation is a natural point to tighten it, but that's a decision for the migration step, not this inventory.
- The FAISS index for `/process_pdf/` is rebuilt from scratch on every request with no caching — worth deciding during migration whether per-document caching/persistence is wanted.
- `/chatbot`, which the frontend's `QueryPage.jsx` already calls, does not exist anywhere in this backend either — it would be new work, not a port of existing logic.
- The frontend calls this backend at a hardcoded `http://127.0.0.1:8080/...` base URL (see `CLAUDE.md`) — consolidation will require updating every one of those call sites in `legaily-frontend/src/components/`, same as for the Node backend's URLs.
- `render.yaml`'s uvicorn port (`8000`) still disagrees with `main.py`'s own `__main__` block and every frontend call site (`8080`) — an existing inconsistency (see `CLAUDE.md`), unrelated to this migration but worth resolving alongside it.
