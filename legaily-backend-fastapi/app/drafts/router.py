"""Draft template endpoints — migrated from
legaily-backend-node/routes/draftRoutes.js + controllers/draftController.js
(see migration/plan.md §4 Phases 1-2).

getAllTemplateNames/getTemplate/saveDraft preserve Node's JSON
{"error": ...} shape via ApiError (same mechanism as app/auth,
app/documents). convertFile is the one exception: Node returns PLAIN TEXT
for its error responses (`res.status(400).send("...")`, not
`.json(...)`), so it deliberately does NOT use ApiError — see
app/drafts/service.ConvertFileError and the PlainTextResponse handling
below.

getTemplate takes a file name within the bucket's templates/ folder. It used
to GET any URL it was given (SSRF).

saveDraft activates the validation + Firestore persistence Node's
controller had written but commented out, rather than porting forward the
no-op stub that's actually live today. The success response shape is
unchanged (`{"message": "Draft saved successfully"}`); only requests
missing `documentContent` now get a real 400 instead of a fake
200 — see app/drafts/service.save_draft and migration/plan.md §4 Phase 2.
"""
from typing import List

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.responses import PlainTextResponse

from app.auth.dependencies import get_current_user_id
from app.drafts import service
from app.drafts.schemas import (
    ConvertFileRequest,
    DraftTemplate,
    SaveDraftRequest,
    SaveDraftResponse,
    SaveTemplateRequest,
    TemplateInfo,
)

router = APIRouter()


@router.get("/getAllTemplateNames", response_model=List[TemplateInfo])
async def get_all_template_names():
    return service.list_templates()


# --- templates (added; the routes above are the original Node ports) -------


@router.get("/commonTemplates", response_model=List[DraftTemplate])
async def common_templates():
    """Bundled starting points. Needs no credentials and cannot fail, unlike
    getAllTemplateNames, which reads Firebase Storage and returns an empty
    list until someone uploads files there."""
    return service.list_common_templates()


@router.get("/userTemplates", response_model=List[DraftTemplate])
async def user_templates(user_id: str = Depends(get_current_user_id)):
    return service.list_user_templates(user_id)


@router.post("/userTemplates", response_model=DraftTemplate)
async def create_user_template(
    payload: SaveTemplateRequest, user_id: str = Depends(get_current_user_id)
):
    return service.save_user_template(
        user_id,
        payload.name,
        payload.content,
        payload.category,
        payload.description,
    )


@router.post("/userTemplates/upload", response_model=DraftTemplate)
async def upload_user_template(
    file: UploadFile = File(...),
    name: str = Form(""),
    user_id: str = Depends(get_current_user_id),
):
    """Import a .docx (or .txt) as one of the user's templates.

    Declared before /userTemplates/{template_id} so "upload" isn't captured
    as a template id — though these differ by method, keeping the literal
    path first is the habit that avoids the next one biting.
    """
    return service.import_user_template(user_id, file.filename or "", await file.read(), name)


@router.delete("/userTemplates/{template_id}", response_model=SaveDraftResponse)
async def remove_user_template(template_id: str, user_id: str = Depends(get_current_user_id)):
    service.delete_user_template(user_id, template_id)
    return {"message": "Template deleted successfully"}


@router.get("/getTemplate")
async def get_template(file: str = Query("")):
    text = service.fetch_template(file)
    return PlainTextResponse(content=text)


@router.post("/convertFile")
async def convert_file(payload: ConvertFileRequest):
    try:
        data, media_type, filename = service.convert_file(payload.content, payload.fileType, payload.fileName)
    except service.ConvertFileError as exc:
        return PlainTextResponse(content=exc.message, status_code=exc.status_code)
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/saveDraft", response_model=SaveDraftResponse)
async def save_draft(payload: SaveDraftRequest, user_id: str = Depends(get_current_user_id)):
    service.save_draft(user_id, payload.documentContent)
    return {"message": "Draft saved successfully"}
