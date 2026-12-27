import re
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class AgentProfileResponse(BaseModel):
    id: str
    name: str
    focus: str


class AgentStatus(BaseModel):
    id: str
    name: str
    status: Literal["pending", "running", "completed", "error"] = "pending"
    message: str = ""


class AgentAnalysisResponse(AgentProfileResponse):
    analysis: str
    structured: dict[str, Any] = Field(default_factory=dict)
    status: Literal["completed", "error"] = "completed"
    error: str | None = None


class ScenarioAnalysisRequest(BaseModel):
    scenario: str = Field(max_length=4000)
    # Optional client-generated key. Repeating the same key for the same user
    # returns the original submission instead of running the agents again.
    request_id: str | None = Field(default=None, max_length=128)

    @field_validator("scenario", mode="before")
    @classmethod
    def scenario_must_not_be_blank(cls, value: Any) -> str:
        # Validate *after* stripping so " a " cannot pass a pre-strip length
        # check and then collapse to a single character.
        scenario = value.strip() if isinstance(value, str) else value
        if not isinstance(scenario, str) or not scenario:
            raise ValueError("Scenario cannot be blank.")
        if len(scenario) < 3:
            raise ValueError("Scenario must contain at least 3 characters.")
        return scenario

    @field_validator("request_id", mode="before")
    @classmethod
    def normalize_request_id(cls, value: Any) -> str | None:
        if value is None:
            return None
        key = value.strip() if isinstance(value, str) else value
        if not isinstance(key, str) or not key:
            return None
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", key):
            raise ValueError(
                "request_id may contain letters, numbers, dots, underscores, colons and hyphens only."
            )
        return key


class ScenarioEnhanceResponse(BaseModel):
    enhanced_scenario: str
    facts: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    model: str
    note: str = ""


class EvidenceItem(BaseModel):
    """One traceable claim with stable ID and verification status."""

    id: str
    claim: str
    origin: str = ""
    status: Literal[
        "VERIFIED", "USER_PROVIDED", "UNVERIFIED", "ASSUMPTION", "UNKNOWN"
    ] = "USER_PROVIDED"
    independent_verification: str = "Not performed"
    source: str = ""
    agent: str = ""


class DecisionEvidence(BaseModel):
    """Human-readable support behind a recommendation.

    ``items`` carries provenance for each claim. The string lists are kept for
    backward compatibility with saved runs and the existing UI.
    """

    facts: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    research_findings: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    items: list[EvidenceItem] = Field(default_factory=list)


class ConfidenceAssessment(BaseModel):
    """Separates evidence quality from confidence in the recommended direction."""

    evidence_confidence: str = "low"
    direction_confidence: str = "low"
    basis: list[str] = Field(default_factory=list)


class ValidationIssue(BaseModel):
    agent: str = ""
    field: str = ""
    issue: str
    severity: Literal["error", "warning"] = "warning"


class ScenarioAnalysisResponse(BaseModel):
    scenario: str
    model: str
    recommendation: str
    agents: list[AgentAnalysisResponse]
    requires_approval: bool
    approval_reason: str | None
    evidence: DecisionEvidence = Field(default_factory=DecisionEvidence)
    decision_outcome: str = "final"
    confidence: str = "medium"
    report: dict[str, Any] = Field(default_factory=dict)
    validation: list[ValidationIssue] = Field(default_factory=list)
    agent_statuses: list[AgentStatus] = Field(default_factory=list)
    scenario_id: str = ""
    execution_id: str = ""
    scenario_understanding: dict[str, Any] = Field(default_factory=dict)
    workflow: dict[str, Any] = Field(default_factory=dict)
    confidence_assessment: ConfidenceAssessment = Field(
        default_factory=ConfidenceAssessment
    )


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

    @field_validator("created_at")
    @classmethod
    def created_at_is_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


ReviewStatus = Literal[
    "pending_review", "needs_clarification", "approved", "rejected", "published"
]
ReviewActionType = Literal[
    "approve_ai",
    "edit_approve",
    "manual",
    "approve",
    "publish",
    "reject",
    "request_clarification",
    "reopen",
]


class ReviewAuditEntry(BaseModel):
    action: str
    actor_id: str = ""
    actor_username: str = ""
    from_status: str = ""
    to_status: str = ""
    timestamp: datetime
    reason: str = ""
    version: int | None = None

    @field_validator("timestamp")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class ReviewComment(BaseModel):
    id: str
    kind: Literal["comment", "rejection_reason", "clarification_request", "clarification_response"]
    body: str
    author_username: str = ""
    author_role: str = "admin"
    shared: bool = False
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def created_at_is_utc(cls, value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class ReviewVersion(BaseModel):
    version: int
    created_at: datetime | None = None
    actor_username: str = ""
    action: str
    status: str
    source: str = "ai"
    reason: str = ""
    recommendation: str = ""
    evidence: DecisionEvidence = Field(default_factory=DecisionEvidence)
    decision_outcome: str = ""
    confidence: str = ""
    reconstructed: bool = False

    @field_validator("created_at")
    @classmethod
    def created_at_is_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class ReviewHistory(BaseModel):
    """One decision's review record. Owners receive a filtered copy."""

    id: str
    status: str
    comments: list[ReviewComment] = Field(default_factory=list)
    audit_log: list[ReviewAuditEntry] = Field(default_factory=list)
    versions: list[ReviewVersion] = Field(default_factory=list)


class ReviewCommentRequest(BaseModel):
    body: str = Field(max_length=2000)
    shared: bool = False

    @field_validator("body")
    @classmethod
    def body_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A comment cannot be blank.")
        return value.strip()


class ClarificationResponseRequest(BaseModel):
    response: str = Field(max_length=2000)

    @field_validator("response")
    @classmethod
    def response_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A response cannot be blank.")
        return value.strip()


class ScenarioRunSummary(BaseModel):
    workflow_summary: dict[str, Any] = Field(default_factory=dict)
    id: str | None = None
    run_id: str
    status: str = "published"
    review_note: str | None = None
    scenario: str
    model: str
    recommendation: str
    agent_count: int
    created_at: datetime
    duration_ms: int | None = None
    approval_reason: str | None = None
    requires_approval: bool = False
    review_action: str | None = None
    reviewed_by_username: str | None = None
    reviewed_at: datetime | None = None
    memory_used: list[str] = Field(default_factory=list)
    memory_matches: list[MemoryMatch] = Field(default_factory=list)
    feedback: RunFeedback | None = None
    evidence: DecisionEvidence = Field(default_factory=DecisionEvidence)
    decision_outcome: str = "final"
    confidence: str = "medium"
    scenario_id: str = ""
    execution_id: str = ""
    confidence_assessment: ConfidenceAssessment = Field(
        default_factory=ConfidenceAssessment
    )

    @field_validator("created_at")
    @classmethod
    def created_at_is_utc(cls, value: datetime) -> datetime:
        """MongoDB returns naive datetimes that are stored in UTC."""
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    @field_validator("reviewed_at")
    @classmethod
    def reviewed_at_is_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class ScenarioRunDetail(ScenarioRunSummary):
    agents: list[AgentAnalysisResponse]
    report: dict[str, Any] = Field(default_factory=dict)
    validation: list[ValidationIssue] = Field(default_factory=list)
    agent_statuses: list[AgentStatus] = Field(default_factory=list)
    workflow: dict[str, Any] = Field(default_factory=dict)


class ScenarioSubmissionResponse(BaseModel):
    id: str
    status: str
    scenario: str
    model: str
    recommendation: str | None
    agents: list[AgentAnalysisResponse]
    requires_approval: bool = False
    approval_reason: str | None
    review_action: str | None = None
    reviewed_by_username: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    run_id: str | None = None
    memory_used: list[str] = Field(default_factory=list)
    memory_matches: list[MemoryMatch] = Field(default_factory=list)
    evidence: DecisionEvidence = Field(default_factory=DecisionEvidence)
    decision_outcome: str = "final"
    confidence: str = "medium"
    report: dict[str, Any] = Field(default_factory=dict)
    validation: list[ValidationIssue] = Field(default_factory=list)
    agent_statuses: list[AgentStatus] = Field(default_factory=list)
    scenario_id: str = ""
    execution_id: str = ""
    workflow: dict[str, Any] = Field(default_factory=dict)
    confidence_assessment: ConfidenceAssessment = Field(
        default_factory=ConfidenceAssessment
    )

    @field_validator("reviewed_at")
    @classmethod
    def submission_reviewed_at_is_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class AdminReviewItem(BaseModel):
    id: str
    username: str
    scenario: str
    model: str
    status: str = "pending_review"
    run_id: str | None = None
    draft_recommendation: str
    final_recommendation: str | None = None
    agents: list[AgentAnalysisResponse]
    approval_reason: str
    review_action: str | None = None
    reviewed_by_username: str | None = None
    reviewed_at: datetime | None = None
    audit_log: list[ReviewAuditEntry] = Field(default_factory=list)
    comments: list[ReviewComment] = Field(default_factory=list)
    version: int = 1
    created_at: datetime
    evidence: DecisionEvidence = Field(default_factory=DecisionEvidence)
    report: dict[str, Any] = Field(default_factory=dict)
    decision_outcome: str = "final"
    confidence: str = "medium"
    scenario_id: str = ""
    execution_id: str = ""

    @field_validator("created_at")
    @classmethod
    def created_at_is_utc(cls, value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    @field_validator("reviewed_at")
    @classmethod
    def admin_reviewed_at_is_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class ReviewActionRequest(BaseModel):
    action: ReviewActionType
    recommendation: str | None = Field(default=None, max_length=4000)
    reason: str = Field(default="", max_length=2000)
    # The version the reviewer was looking at; a newer one rejects the action.
    expected_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_action_fields(self) -> "ReviewActionRequest":
        if self.recommendation is not None:
            self.recommendation = self.recommendation.strip()
        if self.action in {"manual", "edit_approve"} and not self.recommendation:
            raise ValueError("A recommendation is required for manual or edited approval.")
        self.reason = self.reason.strip()
        if self.action in {"reject", "request_clarification", "reopen"} and not self.reason:
            raise ValueError("A reason is required for this action.")
        return self


class ReviewActionResponse(BaseModel):
    id: str
    status: str
    review_action: ReviewActionType
    recommendation: str | None = None


class RunFeedbackRequest(BaseModel):
    helpful: bool | None = None
    note: str = Field(default="", max_length=1000)
    outcome: Literal["worked", "partial", "did_not_work"] | None = None

    @field_validator("note")
    @classmethod
    def normalize_note(cls, value: str) -> str:
        return value.strip()
