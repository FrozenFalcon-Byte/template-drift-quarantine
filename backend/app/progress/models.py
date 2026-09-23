"""Schema for the build tracker (progress/progress.json).

The tracker is the single source of truth for the temporary progress
dashboard. It is edited through scripts/progress.py and streamed to the
dashboard by the /api/progress/stream endpoint.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["todo", "active", "done", "blocked"]
LogKind = Literal["start", "done", "note", "decision", "blocker", "test", "metric"]


class Task(BaseModel):
    id: str
    title: str
    status: Status = "todo"
    note: str | None = None
    updated_at: datetime | None = None


class Phase(BaseModel):
    id: str
    title: str
    summary: str
    # Which of the four mechanism steps this phase builds, if any (1-4).
    mechanism_step: int | None = None
    tasks: list[Task] = Field(default_factory=list)


class Metric(BaseModel):
    id: str
    label: str
    description: str
    unit: Literal["%", "ms", "count"] = "%"
    # Whether a higher value is better; drives the colour of the delta.
    higher_is_better: bool = True
    core: bool = False
    value: float | None = None
    target: float | None = None
    updated_at: datetime | None = None


class Guardrail(BaseModel):
    id: str
    rule: str
    why: str
    status: Literal["held", "at_risk", "violated"] = "held"
    note: str | None = None


class LogEntry(BaseModel):
    ts: datetime
    kind: LogKind
    message: str
    phase: str | None = None


class Question(BaseModel):
    id: str
    text: str
    status: Literal["open", "answered"] = "open"
    answer: str | None = None


class Project(BaseModel):
    name: str
    tagline: str
    started_at: datetime


class Tracker(BaseModel):
    project: Project
    focus: str
    updated_at: datetime
    phases: list[Phase]
    metrics: list[Metric]
    guardrails: list[Guardrail]
    questions: list[Question] = Field(default_factory=list)
    log: list[LogEntry] = Field(default_factory=list)


class PhaseSummary(BaseModel):
    id: str
    status: Status
    done: int
    total: int
    percent: float


class Snapshot(BaseModel):
    """What the dashboard receives: the tracker plus derived rollups."""

    tracker: Tracker
    overall_percent: float
    tasks_done: int
    tasks_total: int
    active_phase: str | None
    phases: list[PhaseSummary]
    revision: str
