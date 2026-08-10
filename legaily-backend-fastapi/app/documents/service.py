"""Document sharing — upload a file, get a share code, redeem the code.

Originally a "judge uploads / lawyer retrieves" pair migrated from
legaily-backend-node/controllers/pdfController.js. That premise never
worked: files were stored under `{email}/{uuid}/` and retrieval listed the
prefix for the *caller's own* email, so the only person who could redeem a
code was the person who created it. The judge/lawyer framing also had no
role checks behind it — any signed-in user saw both screens.

Reframed as a plain share link:

  * Files live at `shares/{code}/{filename}`, keyed on the code ALONE.
  * The code is a uuid4 — 122 bits of entropy, so it IS the secret, the
    same model as an unlisted share URL. Knowing it grants access; not
    knowing it makes the file unguessable.
  * The uploader gets the code back in the response (and by email) and
    passes it to whoever should have the file.

CAVEAT, unchanged from before and worth stating plainly: /api/pdf/* is
unauthenticated. The code is the only thing protecting a file, so treat it
like a password — anyone holding it can download the document, and there is
no per-user access control or audit trail. Fine for sharing a filing with
opposing counsel; not fine for anything that needs to prove who fetched it.

MIGRATION NOTE: files uploaded under the old `{email}/{uuid}/` convention
are not reachable through the new code-only lookup. Nothing migrates them;
they can still be found in the bucket by email prefix if ever needed.
"""
import uuid as uuid_lib
from typing import Tuple

from app.core.errors import ApiError
from app.core.firebase import get_bucket
from app.email.service import send_unique_id_email

SHARE_PREFIX = "shares"


def upload_file(email: str, filename: str, content: bytes, content_type: str) -> str:
    """Store a file under a fresh share code and return the code.

    `email` is only used to notify the uploader — it is no longer part of
    the storage path, because keying the path on it is what made the file
    unreachable by anyone else.
    """
    if not email:
        raise ApiError(400, "Email is required")
    if not filename or not content:
        raise ApiError(400, "No file uploaded")

    code = str(uuid_lib.uuid4())
    blob = get_bucket().blob(f"{SHARE_PREFIX}/{code}/{filename}")
    blob.upload_from_string(content, content_type=content_type or "application/pdf")

    # Best-effort: the code is already returned in the response, so a mail
    # failure must not fail the upload and lose the file the user just sent.
    try:
        send_unique_id_email(email, code)
    except Exception:  # noqa: BLE001 - notification is not the operation
        pass

    return code


def retrieve_file(code: str) -> Tuple[bytes, str]:
    """Fetch a shared file by its code. No email, no caller identity — the
    code is the credential."""
    if not code:
        raise ApiError(400, "Missing share code")

    blobs = list(get_bucket().list_blobs(prefix=f"{SHARE_PREFIX}/{code}/"))
    if not blobs:
        raise ApiError(404, "No document found for that share code")

    blob = blobs[0]
    content = blob.download_as_bytes()
    if not content:
        raise ApiError(404, "File content is empty")

    filename = blob.name.rsplit("/", 1)[-1]
    return content, filename
