from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator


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


class ScenarioRunSummary(BaseModel):
    run_id: str
    scenario: str
    model: str
    recommendation: str
    agent_count: int
    created_at: datetime
    duration_ms: int | None = None
    memory_used: list[str] = Field(default_factory=list)

    @field_validator("created_at")
    @classmethod
    def created_at_is_utc(cls, value: datetime) -> datetime:
        """MongoDB returns naive datetimes that are stored in UTC."""
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class ScenarioRunDetail(ScenarioRunSummary):
    agents: list[AgentAnalysisResponse]
