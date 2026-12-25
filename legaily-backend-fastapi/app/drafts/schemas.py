"""Pydantic request/response models for drafts — migrated from
legaily-backend-node/controllers/draftController.js.
"""
from pydantic import BaseModel, Field


class TemplateInfo(BaseModel):
    name: str
    # Pass back to GET /getTemplate?file=
    file: str


class ConvertFileRequest(BaseModel):
    content: str = ""
    fileType: str = ""
    fileName: str = ""


class DraftSummary(BaseModel):
    id: str
    name: str
    updated_at: str = ""


class SavedDraft(DraftSummary):
    revision: int


class Draft(SavedDraft):
    content: str


class SaveDraftRequest(BaseModel):
    name: str = Field("", max_length=200)
    content: str = ""
    # The revision the editor last saw; 0 for a new draft.
    revision: int = Field(0, ge=0)
    # Random id of the open editor, so it can resend its own save.
    editor: str = Field("", max_length=64)


class MessageResponse(BaseModel):
    message: str


# --- templates (new; not ports of anything) --------------------------------
# The original feature only had TemplateInfo above — {name, url} pairs from
# Firebase Storage, needing a second fetch to get the body. These carry their
# content inline instead, so picking a template is one request.


class DraftTemplate(BaseModel):
    id: str
    name: str
    category: str = ""
    description: str = ""
    content: str


class SaveTemplateRequest(BaseModel):
    name: str
    content: str
    category: str = "My templates"
    description: str = ""
