"""Pydantic request/response models for drafts — migrated from
legaily-backend-node/controllers/draftController.js.
"""
from pydantic import BaseModel


class TemplateInfo(BaseModel):
    name: str
    url: str


class ConvertFileRequest(BaseModel):
    content: str = ""
    fileType: str = ""
    fileName: str = ""


class SaveDraftRequest(BaseModel):
    userId: str = ""
    documentContent: str = ""


class SaveDraftResponse(BaseModel):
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
    # From localStorage, unverified server-side — same caveat as saved cases.
    userId: str
    name: str
    content: str
    category: str = "My templates"
    description: str = ""
