from fastapi import APIRouter, HTTPException

from backend.agents.roles import AGENT_ROLES
from backend.api.schemas.scenarios import (
    AgentProfileResponse,
    ScenarioAnalysisRequest,
    ScenarioAnalysisResponse,
)
from backend.llm.ollama_client import (
    OllamaClient,
    OllamaHTTPError,
    OllamaResponseError,
    OllamaUnavailable,
)
from backend.workflow.scenario_analysis import analyze_scenario

router = APIRouter(prefix="/api")
ollama_client = OllamaClient()


@router.get("/agents", response_model=list[AgentProfileResponse])
def list_agents() -> list[AgentProfileResponse]:
    return [
        AgentProfileResponse(id=role.id, name=role.name, focus=role.focus)
        for role in AGENT_ROLES
    ]


@router.post(
    "/scenarios/analyze",
    response_model=ScenarioAnalysisResponse,
)
async def analyze_scenario_route(
    request: ScenarioAnalysisRequest,
) -> ScenarioAnalysisResponse:
    try:
        return await analyze_scenario(request.scenario, ollama_client)
    except OllamaUnavailable as error:
        raise HTTPException(
            status_code=503,
            detail=(
                f"Ollama is unavailable at {ollama_client.base_url}. "
                "Start Ollama and try again."
            ),
        ) from error
    except OllamaHTTPError as error:
        if error.status_code == 404:
            detail = (
                f"Ollama could not find model '{ollama_client.model}'. "
                f"Pull it with `ollama pull {ollama_client.model}`."
            )
        else:
            detail = str(error)
        raise HTTPException(status_code=502, detail=detail) from error
    except OllamaResponseError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
