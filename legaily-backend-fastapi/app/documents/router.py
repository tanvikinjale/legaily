"""Document sharing endpoints — upload for a code, redeem a code.

Originally the judge-upload / lawyer-access pair migrated from
legaily-backend-node. The paths (/api/pdf/upload, /api/pdf/access) and the
`uniqueID` field name are kept so nothing external breaks, but the
behaviour behind them changed deliberately — see app/documents/service.py
for why the old email-keyed retrieval could never work between two people.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Response, UploadFile
from fastapi import File as FastAPIFile

from app.auth.dependencies import get_current_user
from app.core.errors import ApiError
from app.documents import service
from app.documents.schemas import AccessRequest, UploadResponse

router = APIRouter()


@router.post("/upload", response_model=UploadResponse)
async def upload(
    file: Optional[UploadFile] = FastAPIFile(None),
    current_user: dict = Depends(get_current_user),
):
    # The notification goes to the caller's own verified-token email. Taking
    # it from the form let anyone make this server email any address.
    email = current_user.get("email") or ""
    content = await file.read() if file is not None else b""
    filename = file.filename if file is not None else ""
    content_type = file.content_type if file is not None else None
    try:
        code = service.upload_file(email, filename or "", content, content_type)
    except ApiError:
        raise
    except Exception as exc:
        # Matches pdfController.js's generic catch (error) -> 500.
        raise ApiError(500, "Internal server error") from exc
    return {"message": "Document uploaded. Share the code below.", "code": code}


@router.post("/access")
async def access(payload: AccessRequest):
    try:
        content, filename = service.retrieve_file(payload.uniqueID)
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(500, "Internal server error") from exc
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
