<<<<<<< HEAD
=======
import asyncio
import logging
>>>>>>> Memory-&-Database-Developer
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pymongo.database import Database
<<<<<<< HEAD
=======
from pymongo.errors import PyMongoError
>>>>>>> Memory-&-Database-Developer
from starlette.concurrency import run_in_threadpool

from backend.agents.roles import AGENT_ROLES
from backend.auth import get_current_user
from backend.api.schemas.scenarios import (
    AgentProfileResponse,
    ScenarioAnalysisRequest,
    ScenarioSubmissionResponse,
)
from backend.database import get_database
from backend.llm.ollama_client import (
    OllamaClient,
    OllamaHTTPError,
    OllamaResponseError,
    OllamaUnavailable,
)
<<<<<<< HEAD
from backend.workflow.scenario_analysis import analyze_scenario

router = APIRouter(prefix="/api")
ollama_client = OllamaClient()
=======
from backend.scenario_cache import (
    get_shared_answer,
    is_shareable_scenario,
    scenario_cache_key,
    store_shared_answer,
)
from backend.workflow.memory_bridge import RunMemory
from backend.workflow.scenario_analysis import analyze_scenario
from database.models import DatabaseError
from database.repository import trace, workflowruns

router = APIRouter(prefix="/api")
ollama_client = OllamaClient()
logger = logging.getLogger(__name__)
>>>>>>> Memory-&-Database-Developer


def _scenario_response(review: dict) -> ScenarioSubmissionResponse:
    approved = review["status"] == "approved"
    show_agent_outputs = approved and review.get("review_action") != "manual"
    return ScenarioSubmissionResponse(
        id=str(review["_id"]),
        status=review["status"],
        scenario=review["scenario"],
        model=review["model"],
        recommendation=review["final_recommendation"] if approved else None,
        agents=review["agents"] if show_agent_outputs else [],
        approval_reason=review["approval_reason"],
<<<<<<< HEAD
=======
        run_id=review.get("run_id"),
>>>>>>> Memory-&-Database-Developer
    )


@router.get("/agents", response_model=list[AgentProfileResponse])
def list_agents() -> list[AgentProfileResponse]:
    return [
        AgentProfileResponse(id=role.id, name=role.name, focus=role.focus)
        for role in AGENT_ROLES
    ]


@router.post(
    "/scenarios/analyze",
    response_model=ScenarioSubmissionResponse,
)
async def analyze_scenario_route(
    request: ScenarioAnalysisRequest,
    database: Database = Depends(get_database),
    user: dict[str, str] = Depends(get_current_user),
) -> ScenarioSubmissionResponse:
<<<<<<< HEAD
    try:
        analysis = await analyze_scenario(request.scenario, ollama_client)
=======
    scenario_key = scenario_cache_key(request.scenario, ollama_client.model)
    reviews = database["scenario_reviews"]
    existing_review = await run_in_threadpool(
        reviews.find_one,
        {"user_id": user["id"], "scenario_key": scenario_key},
        sort=[("created_at", -1)],
    )
    if existing_review is None:
        existing_review = await run_in_threadpool(
            reviews.find_one,
            {
                "user_id": user["id"],
                "scenario": request.scenario,
                "model": ollama_client.model,
            },
            sort=[("created_at", -1)],
        )
    if existing_review is not None:
        return _scenario_response(existing_review)

    shareable = is_shareable_scenario(request.scenario)
    if shareable:
        try:
            cached_answer = await run_in_threadpool(
                get_shared_answer, database, scenario_key
            )
        except PyMongoError as error:
            logger.warning(
                "Shared scenario cache lookup failed (%s)",
                type(error).__name__,
            )
            cached_answer = None
        if cached_answer is not None:
            cached_review = {
                "user_id": user["id"],
                "username": user["username"],
                "scenario": request.scenario,
                "model": cached_answer["model"],
                "draft_recommendation": cached_answer["recommendation"],
                "final_recommendation": cached_answer["recommendation"],
                "agents": cached_answer.get("agents", []),
                "status": "approved",
                "approval_reason": None,
                "run_id": None,
                "review_action": "cache",
                "scenario_key": scenario_key,
                "cache_candidate": True,
                "cache_hit": True,
                "created_at": datetime.now(timezone.utc),
            }
            insert_result = await run_in_threadpool(
                reviews.insert_one, cached_review
            )
            return _scenario_response(
                {**cached_review, "_id": insert_result.inserted_id}
            )

    try:
        memory = RunMemory(
            request.scenario,
            customer_id=None if shareable else user["id"],
        )
        analysis = await analyze_scenario(request.scenario, ollama_client, memory)
>>>>>>> Memory-&-Database-Developer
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

    review_status = (
        "pending_review" if analysis.requires_approval else "approved"
    )
    final_recommendation = (
        None if analysis.requires_approval else analysis.recommendation
    )
    review_document = {
        "user_id": user["id"],
        "username": user["username"],
        "scenario": analysis.scenario,
        "model": analysis.model,
        "draft_recommendation": analysis.recommendation,
        "final_recommendation": final_recommendation,
        "agents": [agent.model_dump() for agent in analysis.agents],
        "status": review_status,
        "approval_reason": analysis.approval_reason,
<<<<<<< HEAD
=======
        "run_id": analysis.run_id,
        "scenario_key": scenario_key,
        "cache_candidate": shareable and memory.mongo_context_available,
>>>>>>> Memory-&-Database-Developer
        "created_at": datetime.now(timezone.utc),
    }
    insert_result = await run_in_threadpool(
        database["scenario_reviews"].insert_one,
        review_document,
    )
<<<<<<< HEAD
=======
    if (
        review_status == "approved"
        and review_document["cache_candidate"]
        and final_recommendation
    ):
        try:
            await run_in_threadpool(
                store_shared_answer,
                database,
                cache_key=scenario_key,
                model=analysis.model,
                recommendation=final_recommendation,
                agents=review_document["agents"],
            )
        except PyMongoError as error:
            logger.warning(
                "Shared scenario cache write failed (%s)",
                type(error).__name__,
            )
>>>>>>> Memory-&-Database-Developer
    return ScenarioSubmissionResponse(
        id=str(insert_result.inserted_id),
        status=review_status,
        scenario=analysis.scenario,
        model=analysis.model,
        recommendation=final_recommendation,
        agents=[] if analysis.requires_approval else analysis.agents,
        approval_reason=analysis.approval_reason,
<<<<<<< HEAD
    )


=======
        run_id=analysis.run_id,
    )


@router.get("/runs/{run_id}")
async def get_run(
    run_id: str,
    user: dict[str, str] = Depends(get_current_user),
) -> dict:
    """Return a user's saved workflow and its agent trace."""
    try:
        run = await asyncio.to_thread(workflowruns.get_workflow_run, run_id)
        if run is None or run.get("customer_id") != user["id"]:
            raise HTTPException(status_code=404, detail="Run not found.")
        steps = await asyncio.to_thread(trace.get_traces, run_id)
    except DatabaseError as error:
        raise HTTPException(status_code=503, detail="Database is unavailable.") from error
    return {"run": run, "trace": steps}


>>>>>>> Memory-&-Database-Developer
@router.get(
    "/scenarios/{scenario_id}",
    response_model=ScenarioSubmissionResponse,
)
def get_scenario_result(
    scenario_id: str,
    database: Database = Depends(get_database),
    user: dict[str, str] = Depends(get_current_user),
) -> ScenarioSubmissionResponse:
    if not ObjectId.is_valid(scenario_id):
        raise HTTPException(status_code=404, detail="Scenario not found.")
    review = database["scenario_reviews"].find_one(
        {"_id": ObjectId(scenario_id), "user_id": user["id"]}
    )
    if review is None:
        raise HTTPException(status_code=404, detail="Scenario not found.")
    return _scenario_response(review)
