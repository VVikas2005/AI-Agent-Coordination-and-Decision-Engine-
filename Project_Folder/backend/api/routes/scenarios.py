import logging
import time

from fastapi import APIRouter, HTTPException, Query

from backend.agents.roles import AGENT_ROLES
from backend.api.schemas.scenarios import (
    AgentProfileResponse,
    ScenarioAnalysisRequest,
    ScenarioRunDetail,
    ScenarioRunSummary,
)
from backend.llm.ollama_client import (
    OllamaClient,
    OllamaHTTPError,
    OllamaResponseError,
    OllamaUnavailable,
)
from backend.workflow.scenario_analysis import analyze_scenario
from db.mongo import StorageError
from db.repository import scenario_runs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")
ollama_client = OllamaClient()


@router.get("/agents", response_model=list[AgentProfileResponse])
def list_agents() -> list[AgentProfileResponse]:
    return [
        AgentProfileResponse(id=role.id, name=role.name, focus=role.focus)
        for role in AGENT_ROLES
    ]


@router.post("/scenarios/analyze", response_model=ScenarioRunDetail)
async def analyze_scenario_route(
    request: ScenarioAnalysisRequest,
) -> ScenarioRunDetail:
    started = time.perf_counter()
    relevant_runs: list[dict] = []
    try:
        relevant_runs = scenario_runs.find_relevant_runs(
            request.scenario,
            limit=3,
        )
    except StorageError as error:
        logger.warning("Long-term memory lookup failed: %s", error)

    try:
        analysis = await analyze_scenario(
            request.scenario,
            ollama_client,
            past_runs=relevant_runs,
        )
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

    duration_ms = round((time.perf_counter() - started) * 1000)
    try:
        stored = scenario_runs.save_scenario_run(
            analysis,
            duration_ms=duration_ms,
            memory_used=[run["run_id"] for run in relevant_runs],
        )
    except StorageError as error:
        logger.exception("Could not save the scenario run to MongoDB")
        raise HTTPException(
            status_code=503,
            detail=(
                "The analysis finished but could not be saved to MongoDB. "
                f"Check that MongoDB is running ({error})."
            ),
        ) from error

    return ScenarioRunDetail(**stored)


@router.get("/runs", response_model=list[ScenarioRunSummary])
def list_scenario_runs_route(
    limit: int = Query(default=20, ge=1, le=100),
    skip: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=200),
) -> list[ScenarioRunSummary]:
    try:
        documents = scenario_runs.list_scenario_runs(
            limit=limit,
            skip=skip,
            query=q,
        )
    except StorageError as error:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB is unavailable: {error}",
        ) from error
    return [ScenarioRunSummary(**document) for document in documents]


@router.get("/runs/stats")
def scenario_run_stats() -> dict[str, int]:
    try:
        return {"total_runs": scenario_runs.count_scenario_runs()}
    except StorageError as error:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB is unavailable: {error}",
        ) from error


@router.get("/runs/{run_id}", response_model=ScenarioRunDetail)
def get_scenario_run_route(run_id: str) -> ScenarioRunDetail:
    try:
        document = scenario_runs.get_scenario_run(run_id)
    except StorageError as error:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB is unavailable: {error}",
        ) from error
    if document is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' was not found.")
    return ScenarioRunDetail(**document)
