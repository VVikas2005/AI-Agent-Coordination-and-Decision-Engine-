from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class AgentProfileResponse(BaseModel):
    id: str
    name: str
    focus: str


class AgentAnalysisResponse(AgentProfileResponse):
    analysis: str


class ScenarioAnalysisRequest(BaseModel):
    scenario: str = Field(min_length=3, max_length=4000)

    @field_validator("scenario")
    @classmethod
    def scenario_must_not_be_blank(cls, value: str) -> str:
        scenario = value.strip()
        if not scenario:
            raise ValueError("Scenario cannot be blank.")
        return scenario


class DecisionEvidence(BaseModel):
    """Human-readable support behind a recommendation.

    These are extracted from the Decision Agent's labeled output, not generated
    by a separate scoring step. Empty lists are normal for older saved runs.
    """

    facts: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)


class ScenarioAnalysisResponse(BaseModel):
    scenario: str
    model: str
    recommendation: str
    agents: list[AgentAnalysisResponse]
    requires_approval: bool
    approval_reason: str | None
    evidence: DecisionEvidence = Field(default_factory=DecisionEvidence)


class RunFeedback(BaseModel):
    helpful: bool | None = None
    note: str = ""
    outcome: Literal["worked", "partial", "did_not_work"] | None = None
    updated_at: datetime | None = None

    @field_validator("updated_at")
    @classmethod
    def updated_at_is_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class MemoryMatch(BaseModel):
    """A past approved run reused as context, with a human-readable reason."""

    run_id: str
    scenario: str = ""
    recommendation: str = ""
    why: str = ""
    overlap: list[str] = Field(default_factory=list)
    created_at: datetime | None = None


class ScenarioRunSummary(BaseModel):
    run_id: str
    scenario: str
    model: str
    recommendation: str
    agent_count: int
    created_at: datetime
    duration_ms: int | None = None
    memory_used: list[str] = Field(default_factory=list)
    memory_matches: list[MemoryMatch] = Field(default_factory=list)
    feedback: RunFeedback | None = None
    evidence: DecisionEvidence = Field(default_factory=DecisionEvidence)

    @field_validator("created_at")
    @classmethod
    def created_at_is_utc(cls, value: datetime) -> datetime:
        """MongoDB returns naive datetimes that are stored in UTC."""
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class ScenarioRunDetail(ScenarioRunSummary):
    agents: list[AgentAnalysisResponse]


class ScenarioSubmissionResponse(BaseModel):
    id: str
    status: Literal["pending_review", "approved"]
    scenario: str
    model: str
    recommendation: str | None
    agents: list[AgentAnalysisResponse]
    approval_reason: str | None
    run_id: str | None = None
    memory_used: list[str] = Field(default_factory=list)
    memory_matches: list[MemoryMatch] = Field(default_factory=list)
    evidence: DecisionEvidence = Field(default_factory=DecisionEvidence)


class AdminReviewItem(BaseModel):
    id: str
    username: str
    scenario: str
    model: str
    draft_recommendation: str
    agents: list[AgentAnalysisResponse]
    approval_reason: str
    created_at: datetime
    evidence: DecisionEvidence = Field(default_factory=DecisionEvidence)


class ReviewActionRequest(BaseModel):
    action: Literal["approve_ai", "manual"]
    recommendation: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def require_manual_recommendation(self) -> "ReviewActionRequest":
        if self.recommendation is not None:
            self.recommendation = self.recommendation.strip()
        if self.action == "manual" and not self.recommendation:
            raise ValueError("A manual recommendation is required.")
        return self


class ReviewActionResponse(BaseModel):
    id: str
    status: Literal["approved"]
    recommendation: str


class RunFeedbackRequest(BaseModel):
    helpful: bool | None = None
    note: str = Field(default="", max_length=1000)
    outcome: Literal["worked", "partial", "did_not_work"] | None = None

    @field_validator("note")
    @classmethod
    def normalize_note(cls, value: str) -> str:
        return value.strip()
