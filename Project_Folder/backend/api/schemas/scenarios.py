from datetime import datetime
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


class ScenarioAnalysisResponse(BaseModel):
    scenario: str
    model: str
    recommendation: str
    agents: list[AgentAnalysisResponse]
    requires_approval: bool
    approval_reason: str | None
<<<<<<< HEAD
=======
    run_id: str | None = None
>>>>>>> Memory-&-Database-Developer


class ScenarioSubmissionResponse(BaseModel):
    id: str
    status: Literal["pending_review", "approved"]
    scenario: str
    model: str
    recommendation: str | None
    agents: list[AgentAnalysisResponse]
    approval_reason: str | None
<<<<<<< HEAD
=======
    run_id: str | None = None
>>>>>>> Memory-&-Database-Developer


class AdminReviewItem(BaseModel):
    id: str
    username: str
    scenario: str
    model: str
    draft_recommendation: str
    agents: list[AgentAnalysisResponse]
    approval_reason: str
    created_at: datetime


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
