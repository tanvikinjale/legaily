"""Draft template endpoints — migrated from
legaily-backend-node/routes/draftRoutes.js + controllers/draftController.js
(see migration/plan.md §4 Phases 1-2).

getAllTemplateNames/getTemplate preserve Node's JSON
{"error": ...} shape via ApiError (same mechanism as app/auth,
app/documents). convertFile is the one exception: Node returns PLAIN TEXT
for its error responses (`res.status(400).send("...")`, not
`.json(...)`), so it deliberately does NOT use ApiError — see
app/drafts/service.ConvertFileError and the PlainTextResponse handling
below.

getTemplate takes a file name within the bucket's templates/ folder. It used
to GET any URL it was given (SSRF).

Node's saveDraft (one draft per user, never readable again) is replaced by
/mine: a list of drafts that the editor saves by itself.
"""
from typing import List

from fastapi import APIRouter, Depends, File, Form, Path, Query, Response, UploadFile
from fastapi.responses import PlainTextResponse

from app.auth.dependencies import get_current_user_id
from app.drafts import service
from app.drafts.schemas import (
    ConvertFileRequest,
    Draft,
    DraftSummary,
    DraftTemplate,
    MessageResponse,
    SavedDraft,
    SaveDraftRequest,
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


@router.delete("/userTemplates/{template_id}", response_model=MessageResponse)
async def remove_user_template(template_id: str, user_id: str = Depends(get_current_user_id)):
    service.delete_user_template(user_id, template_id)
    return {"message": "Template deleted successfully"}


@router.get("/getTemplate")
async def get_template(file: str = Query("")):
    text = service.fetch_template(file)
    return PlainTextResponse(content=text)


@router.post("/convertFile")
def convert_file(payload: ConvertFileRequest):
    try:
        data, media_type, filename = service.convert_file(payload.content, payload.fileType, payload.fileName)
    except service.ConvertFileError as exc:
        return PlainTextResponse(content=exc.message, status_code=exc.status_code)
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- the user's drafts ------------------------------------------------------
# Plain `def`, so the Firestore calls run in a thread: autosave makes these
# frequent, and they would otherwise hold up every other request.

DraftId = Path(pattern=r"^[A-Za-z0-9-]{1,64}$")


@router.get("/mine", response_model=List[DraftSummary])
def list_drafts(user_id: str = Depends(get_current_user_id)):
    return service.list_drafts(user_id)


@router.get("/mine/{draft_id}", response_model=Draft)
def get_draft(draft_id: str = DraftId, user_id: str = Depends(get_current_user_id)):
    return service.get_draft(user_id, draft_id)


@router.put("/mine/{draft_id}", response_model=SavedDraft)
def save_draft(
    payload: SaveDraftRequest,
    draft_id: str = DraftId,
    user_id: str = Depends(get_current_user_id),
):
    return service.save_draft(
        user_id, draft_id, payload.name, payload.content, payload.revision, payload.editor
    )


@router.delete("/mine/{draft_id}", response_model=MessageResponse)
def delete_draft(draft_id: str = DraftId, user_id: str = Depends(get_current_user_id)):
    service.delete_draft(user_id, draft_id)
    return {"message": "Draft deleted successfully"}
