"""The one table of the Triage module: which suggestion a manager took.

Suggestions themselves are never stored. This only keeps the manager's answer, so that after a few weeks it is
possible to see whether the ranking is any good (do managers take the first name, or someone else?).
"""

from __future__ import annotations

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import BaseModel


class TriageChoice(BaseModel):
    """One assignment made while suggestions were on screen."""

    __tablename__ = "triage_choices"
    __table_args__ = (
        CheckConstraint(
            "rank_of_chosen IS NULL OR rank_of_chosen BETWEEN 1 AND 3",
            name="check_triage_choice_rank_between_1_and_3",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True
    )
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id"), nullable=False)
    chosen_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    chosen_employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id"), nullable=False
    )
    shown_employee_ids: Mapped[list] = mapped_column(
        JSONB, nullable=False, doc="The employee ids that were suggested, best first (at most three)"
    )
    rank_of_chosen: Mapped[int | None] = mapped_column(
        Integer, nullable=True, doc="1, 2 or 3 when the chosen person was one of the suggestions; null = someone else"
    )
