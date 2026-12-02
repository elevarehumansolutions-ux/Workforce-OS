"""The shape of the suggestion answer."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class SuggestedPerson(BaseModel):
    """One suggested owner, with the reasons in words. No score is shown on purpose."""

    employee_id: uuid.UUID
    name: str
    position_title: str
    is_department_head: bool
    clocked_in: bool
    # When they clocked in, for the screen to show in the viewer's own time (like the audit log does).
    clocked_in_at: datetime | None
    reasons: list[str]


class ChoiceRequest(BaseModel):
    """Sent by the screen right after it assigned a task while suggestions were shown."""

    task_id: uuid.UUID
    # The people that were suggested, best first. Empty when none were shown.
    shown: list[uuid.UUID] = Field(default_factory=list, max_length=3)
    chosen_employee_id: uuid.UUID


class ChoiceResponse(BaseModel):
    """Where the chosen person ranked: 1 to 3, or null when the manager picked someone who was not suggested."""

    rank_of_chosen: int | None


class SuggestionsResponse(BaseModel):
    """At most three people, best first, and sentences about the list as a whole."""

    suggestions: list[SuggestedPerson]
    notes: list[str]
