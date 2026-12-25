from datetime import date
from typing import List

from pydantic import BaseModel, Field, field_validator


class Hearing(BaseModel):
    # Letters and digits only: also used as the Google Calendar event id.
    id: str = Field(pattern=r"^[a-z0-9]{5,64}$")
    date: str
    time: str = Field("", pattern=r"^(([01]\d|2[0-3]):[0-5]\d)?$")  # "" = not known
    stage: str = Field("", max_length=60)
    outcome: str = Field("", max_length=1000)
    # The copy in the user's Google Calendar, and what it said when last sent.
    google_event_id: str = Field("", max_length=1024)
    google_sent: str = Field("", max_length=1000)

    @field_validator("date")
    @classmethod
    def real_date(cls, value: str) -> str:
        if len(value) != 10:
            raise ValueError("Use YYYY-MM-DD")
        date.fromisoformat(value)
        return value


class SaveMatterRequest(BaseModel):
    matter_no: str = Field(min_length=1, max_length=120)
    party_name: str = Field("", max_length=200)
    notes: str = Field("", max_length=5000)
    closed: bool = False
    # Limits here keep a matter well under Firestore's 1MB per document.
    hearings: List[Hearing] = Field(min_length=1, max_length=200)
    # The revision last seen; 0 for a new matter.
    revision: int = Field(0, ge=0)


class Matter(SaveMatterRequest):
    id: str


class MessageResponse(BaseModel):
    message: str
