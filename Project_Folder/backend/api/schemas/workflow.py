from typing import Literal

from pydantic import BaseModel, Field, field_validator


class WorkflowRequest(BaseModel):
    request: str = Field(min_length=1, max_length=2000)

    @field_validator("request")
    @classmethod
    def request_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Request must not be blank.")
        return value


class WorkflowStep(BaseModel):
    agent: str
    status: Literal["completed"]
    detail: str


class WorkflowResponse(BaseModel):
    workflow_id: str
    status: Literal["completed"]
    mode: Literal["anthropic", "ollama"]
    model: str
    request: str
    recommendation: str
    steps: list[WorkflowStep]
    limitations: str
