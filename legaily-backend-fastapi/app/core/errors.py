"""Shared HTTP error type used by every migrated router.

Node's controllers (authController.js, pdfController.js, draftController.js)
mostly return errors as {"error": "<message>"} with varying status codes.
FastAPI's default HTTPException instead produces {"detail": ...}, which
would break "the frontend needs no changes yet" — so migrated routers raise
ApiError instead, and app/main.py registers one exception handler that
reproduces Node's exact {"error": ...} shape for all of them.

(Extracted here in this pass from what was previously a one-off AuthError
in app/auth/service.py, now that app/documents and app/drafts need the
identical mechanism — see migration/plan.md §4.)

Note: legaily-backend-node/controllers/draftController.js's convertFile is
a real exception — its error responses are plain text, not JSON (see
app/drafts/router.py) — so that endpoint deliberately does NOT use ApiError.
"""


class ApiError(Exception):
    def __init__(self, status_code: int, message: str, headers: dict | None = None):
        self.status_code = status_code
        self.message = message
        # Optional response headers — added for the rate limiter's
        # Retry-After, which callers need in order to back off correctly.
        self.headers = headers
        super().__init__(message)
