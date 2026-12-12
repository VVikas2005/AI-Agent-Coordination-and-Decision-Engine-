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
