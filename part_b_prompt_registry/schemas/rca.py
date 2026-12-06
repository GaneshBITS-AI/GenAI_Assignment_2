"""Prompt 4 - rca_report_generator: full context -> client-ready RCAReport."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .classifier import RootCauseClassification
from .common import INCIDENT_ID_RE, Priority, RootCauseCategory, Team, TimelineEvent
from .extractor import IncidentRecord
from .validator import SLAAssessment

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


class RCAInput(BaseModel):
    incident: IncidentRecord
    classification: RootCauseClassification
    sla: SLAAssessment
    audience: Literal["client_management", "internal_engineering"] = "client_management"


class WhyStep(BaseModel):
    level: int = Field(ge=1, le=5)
    question: str = Field(min_length=8, max_length=200)
    answer: str = Field(min_length=8, max_length=300)


class CorrectiveAction(BaseModel):
    action_type: Literal["corrective", "preventive", "detective"]
    description: str = Field(min_length=15, max_length=300)
    owner_team: Team
    due_in_days: int = Field(ge=1, le=180)


class RCAReport(BaseModel):
    incident_id: str = Field(pattern=INCIDENT_ID_RE)
    title: str = Field(min_length=10, max_length=150)
    priority: Priority
    root_cause_category: RootCauseCategory
    executive_summary: str = Field(min_length=80, max_length=1200)
    impact_statement: str = Field(min_length=20, max_length=600)
    timeline: list[TimelineEvent] = Field(min_length=2, max_length=25)
    five_whys: list[WhyStep] = Field(min_length=3, max_length=5)
    root_cause_statement: str = Field(min_length=30, max_length=600)
    contributing_factors: list[str] = Field(default_factory=list, max_length=5)
    corrective_actions: list[CorrectiveAction] = Field(min_length=1, max_length=8)
    sla_summary: str = Field(min_length=15, max_length=500)
    lessons_learned: list[str] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def _business_rules(self) -> "RCAReport":
        # BR-R1: 5-whys levels must be consecutive starting at 1.
        levels = [w.level for w in self.five_whys]
        if levels != list(range(1, len(levels) + 1)):
            raise ValueError("BR-R1: five_whys levels must be 1..n in order")
        # BR-R2: every P1 RCA needs a preventive action due within 30 days.
        if self.priority == Priority.P1 and not any(
                a.action_type == "preventive" and a.due_in_days <= 30 for a in self.corrective_actions):
            raise ValueError("BR-R2: P1 RCA needs a preventive action due within 30 days")
        # BR-R3: client-facing reports must not leak PII or infrastructure addresses.
        blob = " ".join([self.executive_summary, self.impact_statement, self.root_cause_statement,
                         *self.contributing_factors, *self.lessons_learned,
                         *[a.description for a in self.corrective_actions]])
        if _EMAIL.search(blob) or _PHONE.search(blob) or _IP.search(blob):
            raise ValueError("BR-R3: report contains an email, phone number or IP address")
        # BR-R4: timeline must be chronological.
        ts = [t.timestamp for t in self.timeline]
        if ts != sorted(ts):
            raise ValueError("BR-R4: timeline must be in chronological order")
        return self
