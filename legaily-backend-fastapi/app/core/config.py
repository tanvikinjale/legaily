"""Centralized settings.

Replaces the scattered os.environ.get(...) calls in the existing top-level
main.py; matches the env-var list documented in CLAUDE.md's "Environment
variables" section. Reading a missing .env is safe: every field has a
default, so importing this module (or running tests) never requires real
secrets.

pydantic v2 moved BaseSettings out into a separate `pydantic-settings`
package (this project upgraded to pydantic v2 in this session — see
CLAUDE.md's Security/Architecture notes on the google-genai/pydantic
conflict this resolved).

Bug found and fixed via a live smoke test (not caught by the mocked test
suite, since nothing there exercises real credential loading):
pydantic-settings' env_file support reads .env into *this* Settings
object's fields only — it does NOT populate os.environ. But
GOOGLE_APPLICATION_CREDENTIALS is read directly from os.environ by
google-auth (via firebase_admin's Application Default Credentials, see
app/core/firebase.py) — a library this app doesn't control the env-loading
of. Without the explicit load_dotenv() below, a real `uvicorn app.main:app`
process never actually gets GOOGLE_APPLICATION_CREDENTIALS into its
environment, and every Storage/Firestore/token-verification call fails
with google.auth.exceptions.DefaultCredentialsError.
"""
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Gemini — see existing top-level main.py
    gemini_api_key: str = ""
    # Was "gemini-2.5-flash", which returns 404 "no longer available to new
    # users" on a current API key — verified live, the old default could not
    # have worked. gemini-3.6-flash is the current stable flash model.
    # Pinned deliberately rather than using the "gemini-flash-latest" alias,
    # which also works but silently shifts model behavior underneath you.
    gemini_model: str = "gemini-3.6-flash"
    # Was "text-embedding-004", which now returns 404 and no longer appears
    # in models.list() at all — the old default could not have worked.
    # gemini-embedding-001 verified live: batches correctly and supports
    # MRL output_dimensionality. (gemini-embedding-2 exists but returned
    # only 1 embedding for a 2-item batch, so it is not a drop-in.)
    gemini_embedding_model: str = "gemini-embedding-001"
    # MRL truncation from the native 3072. 768 keeps the precomputed case
    # matrix at ~30MB instead of ~123MB with negligible retrieval loss.
    # Changing this invalidates case_embeddings.npy — re-run
    # scripts/precompute_case_embeddings.py after any change.
    gemini_embedding_dimensions: int = 768

    # Firebase — ported from legaily-backend-node/config/firebase.js,
    # see migration/plan.md §2-3. firebase_api_key is the Web API key used
    # for Identity Toolkit REST calls (app/auth/service.py); Admin SDK
    # calls (app/core/firebase.py) use Application Default Credentials
    # instead, via GOOGLE_APPLICATION_CREDENTIALS (not a Settings field,
    # read directly by the google-auth library).
    firebase_api_key: str = ""
    firebase_auth_domain: str = ""
    firebase_project_id: str = ""
    firebase_storage_bucket: str = ""
    firebase_messaging_sender_id: str = ""
    firebase_app_id: str = ""
    firebase_measurement_id: str = ""

    # Email — ported from legaily-backend-node/config/nodemailer.js
    email: str = ""
    email_password: str = ""

    # Indian Kanoon — live case search (app/genai/kanoon.py). An empty token
    # is the "not configured yet" signal, not an error: /ask falls back to
    # the local dataset rather than failing, so the app works before signup.
    # Deferred validation matches how gemini_api_key is handled (the check
    # lives in the client factory, not here).
    indian_kanoon_api_token: str = ""
    indian_kanoon_base_url: str = "https://api.indiankanoon.org"

    # LangSmith (app/core/tracing.py). No key means no tracing. The variable
    # names are LangSmith's own, so its setup snippet can be pasted into .env.
    langsmith_api_key: str = ""
    langsmith_tracing: bool = True
    langsmith_endpoint: str = "https://apac.api.smith.langchain.com"
    # The agent must already exist in LangSmith. Replaces LANGSMITH_PROJECT:
    # a trace can go to an agent or a project, not both.
    langsmith_agent_id: str = "legaily"
    langsmith_agent_environment: str = "local"

    # Cost guards for the billed Indian Kanoon calls (app/core/limits.py).
    #
    # The daily cap counts OUTBOUND calls, not requests — cache hits and
    # local-fallback responses are free and don't consume it. 100/day is a
    # deliberately conservative default: worst case Rs 50/day at the Rs 0.50
    # search rate, so a Rs 500 balance survives ten days of sustained abuse,
    # while ordinary use never comes close. Raise it if real traffic starts
    # hitting the ceiling. -1 disables the cap.
    indian_kanoon_daily_call_cap: int = 100
    # Chatbot answers per user per day, India time (app/chats/usage.py). The
    # Gemini free tier allowed 20 requests a day for the WHOLE app, so raise
    # this on a paid plan. 0 blocks the chatbot, -1 removes the limit.
    chatbot_daily_messages: int = 10
    # Per-IP request volume, applied to the billed routes. 20/minute is far
    # above human click rate and far below what a script would want.
    # 0 disables rate limiting.
    rate_limit_requests: int = 20
    rate_limit_window_seconds: int = 60
    # Only enable behind a proxy that overwrites X-Forwarded-For (Render
    # does). Off by default: trusting the header when nothing sets it lets a
    # caller forge a new identity per request and bypass the limiter.
    trust_proxy_headers: bool = False

    # Comma-separated list of origins allowed to call this API from a
    # browser (app/main.py's CORSMiddleware). Defaults to "*" so local dev
    # and pytest are unaffected — set this to the real deployed frontend
    # origin(s) via an env var once known, rather than hardcoding a URL
    # into source that would need a code change + redeploy every time it
    # moves. See cors_allowed_origins_list below for the parsed form.
    cors_allowed_origins: str = "*"

    @property
    def cors_allowed_origins_list(self) -> list[str]:
        # A dashboard-set-but-empty env var (e.g. Render's "sync: false"
        # left blank) reads as "" here, not as the unset default — without
        # this, that would resolve to allow_origins=[] (deny every origin)
        # instead of the intended "wide open until configured".
        origins = [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]
        return origins or ["*"]


settings = Settings()
