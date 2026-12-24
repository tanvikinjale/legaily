"""Unified app entrypoint — see migration/plan.md §1.

Per-user decision (this session): the frontend is being cut over to this
app entirely, and the top-level main.py is being retired for local dev —
this app now owns all of auth, documents, drafts, AND genai (/ask,
/process_pdf/). Not yet reflected in render.yaml or any deployment; that's
a separate decision from "run this locally on 127.0.0.1:8080" and hasn't
been confirmed — see the note in migration/plan.md's decisions-needed
section and this session's summary.
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.auth.dependencies import get_current_user
from app.auth.router import router as auth_router
from app.cases.router import router as cases_router
from app.chats.router import router as chats_router
from app.core import tracing
from app.core.errors import ApiError
from app.diary.router import router as diary_router
from app.documents.router import router as documents_router
from app.drafts.router import router as drafts_router
from app.core.config import settings
from app.genai import kanoon
from app.genai.router import router as genai_router
from app.profile.router import router as profile_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Nothing to set up — the Indian Kanoon client builds itself lazily on
    # first search, so a process that never searches never opens a socket.
    # This exists only to close it cleanly on shutdown, and to send any
    # LangSmith traces still queued.
    yield
    await kanoon.aclose()
    await run_in_threadpool(tracing.flush)


app = FastAPI(title="legAily backend (unified)", lifespan=lifespan)

# Wide open ("*") by default, matching both legaily-backend-node and the
# original legaily-backend-fastapi/main.py — safe for local dev. In a real
# deployment, CORS_ALLOWED_ORIGINS restricts this to the actual frontend
# origin(s); see settings.cors_allowed_origins_list and render.yaml.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ApiError)
async def api_error_handler(request, exc: ApiError):
    # Reproduces legaily-backend-node's {"error": "..."} shape exactly,
    # instead of FastAPI's default {"detail": "..."} HTTPException shape —
    # see app/core/errors.py. Only auth/documents/drafts raise ApiError;
    # genai intentionally keeps using HTTPException's {"detail": ...}
    # shape, matching what the top-level main.py always returned — see
    # app/genai/router.py.
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.message},
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc: Exception):
    # Mirrors the generic `catch (error) { res.status(500).json({error:
    # "Internal server error"}) }` every Node controller falls back to.
    # FastAPI/Starlette resolve handlers by walking the exception's MRO
    # and picking the most specific match, so ApiError and FastAPI's own
    # HTTPException/RequestValidationError are handled by their own
    # handlers first — this only ever catches genuinely unexpected errors.
    return JSONResponse(status_code=500, content={"error": "Internal server error"})


@app.get("/")
async def root():
    # Matches server.js's inline landing/health-check handler exactly.
    return {"status": "success", "message": "Welcome to the Legaily Backend"}


app.include_router(auth_router, prefix="/api/auth", tags=["auth"])

# Everything below needs a verified Firebase ID token. Applied here rather
# than per route so a new endpoint is protected by default. Only the auth
# routes (you can't have a token yet) and the health check are public.
_signed_in = [Depends(get_current_user)]
app.include_router(documents_router, prefix="/api/pdf", tags=["documents"], dependencies=_signed_in)
app.include_router(drafts_router, prefix="/api/drafts", tags=["drafts"], dependencies=_signed_in)
app.include_router(cases_router, prefix="/api/cases", tags=["cases"], dependencies=_signed_in)
app.include_router(chats_router, prefix="/api/chats", tags=["chats"], dependencies=_signed_in)
app.include_router(diary_router, prefix="/api/diary", tags=["diary"], dependencies=_signed_in)
app.include_router(profile_router, prefix="/api/profile", tags=["profile"], dependencies=_signed_in)
app.include_router(genai_router, tags=["genai"], dependencies=_signed_in)
