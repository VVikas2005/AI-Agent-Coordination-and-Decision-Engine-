from pydantic import BaseModel, Field


class WorkflowModelOutput(BaseModel):
    plan: list[str] = Field(
        min_length=3,
        max_length=5,
        description="Three to five ordered, actionable steps; one concise sentence each.",
    )
    analysis: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "At most two concise sentences assessing the options against the "
            "user's objective and constraints. Identify one key risk; do not invent facts."
        ),
    )
    recommendation: str = Field(
        min_length=1,
        max_length=900,
        description=(
            "A complete, request-specific answer in 3 to 5 short sentences. "
            "Respect the user's goal, deadline, and resource limits. Include "
            "concrete steps and metrics tied to the goal. Never invent statistics, "
            "benchmarks, percentages, or company capabilities; use only numbers "
            "stated in the request."
        ),
    )
    decision: str = Field(
        min_length=1,
        max_length=250,
        description=(
            "One concise sentence stating the chosen approach and why. Do not "
            "repeat the recommendation."
        ),
    )
