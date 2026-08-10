"""Request/response models for document sharing.

Reshaped when the judge/lawyer pair became a single share flow — see the
module docstring in app/documents/service.py for why.
"""
from pydantic import BaseModel


class AccessRequest(BaseModel):
    # `uniqueID` keeps its original spelling so an existing caller posting
    # that key still works. `email` is gone: retrieval is keyed on the code
    # alone now, and accepting an email that the server ignores was exactly
    # the confusion the old LawyerView screen created.
    uniqueID: str = ""


class UploadResponse(BaseModel):
    message: str
    # The share code, returned directly rather than only emailed. The
    # uploader needs it in front of them to pass on; making them go and find
    # an email for a string the server already had was needless friction.
    code: str
