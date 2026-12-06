"""Prompt 2 - rootcause_classifier: IncidentRecord -> RootCauseClassification."""
from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from .common import (CHANGE_ID_RE, PRIORITY_MATRIX, Impact, Priority, RootCauseCategory,
                     Team, Urgency)
from .extractor import IncidentRecord


class ChangeRef(BaseModel):
    change_id: str = Field(pattern=CHANGE_ID_RE)
    summary: str = Field(min_length=5, max_length=200)
    window: str = Field(min_length=5, max_length=60, description="e.g. 2026-10-04 01:00-03:00 IST")


class ClassifierInput(BaseModel):
    incident: IncidentRecord
    recent_changes: list[ChangeRef] = Field(default_factory=list, max_length=10)


class RootCauseClassification(BaseModel):
    category: RootCauseCategory
    sub_category: str = Field(min_length=3, max_length=60)
    impact: Impact
    urgency: Urgency
    computed_priority: Priority
    priority_changed: bool
    priority_change_reason: str | None = Field(default=None, max_length=300)
    escalation_team: Team | None = None
    linked_change_id: str | None = Field(default=None, pattern=CHANGE_ID_RE)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str] = Field(min_length=1, max_length=5)
    rationale: str = Field(min_length=20, max_length=600)

    @model_validator(mode="after")
    def _business_rules(self) -> "RootCauseClassification":
        # BR-C1: priority must follow the contractual impact x urgency matrix.
        expected = PRIORITY_MATRIX[(self.impact, self.urgency)]
        if self.computed_priority != expected:
            raise ValueError(
                f"BR-C1: impact={self.impact}, urgency={self.urgency} => {expected.value}, "
                f"got {self.computed_priority.value}")
        # BR-C2: every P1 must name an escalation team.
        if self.computed_priority == Priority.P1 and self.escalation_team is None:
            raise ValueError("BR-C2: P1 incidents must name an escalation_team")
        # BR-C3: change-related root cause must reference the change record.
        if self.category == RootCauseCategory.change_related and not self.linked_change_id:
            raise ValueError("BR-C3: change_related requires linked_change_id")
        # BR-C4: 'unknown' cannot be reported with high confidence.
        if self.category == RootCauseCategory.unknown and self.confidence > 0.6:
            raise ValueError("BR-C4: category 'unknown' requires confidence <= 0.6")
        # BR-C5: a priority change must be justified.
        if self.priority_changed and not self.priority_change_reason:
            raise ValueError("BR-C5: priority_changed=true requires priority_change_reason")
        for e in self.evidence:
            if not (10 <= len(e) <= 240):
                raise ValueError("evidence items must be 10-240 characters")
        return self
