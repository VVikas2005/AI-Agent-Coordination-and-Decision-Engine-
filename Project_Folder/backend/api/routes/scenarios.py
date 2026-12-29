import asyncio
import logging
import os
import time
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError
from starlette.concurrency import run_in_threadpool

from backend.agents.roles import AGENT_ROLES
from backend.api.schemas.scenarios import (
    AgentProfileResponse,
    RunFeedbackRequest,
    ScenarioAnalysisRequest,
    ScenarioEnhanceResponse,
    ScenarioRunDetail,
    ScenarioRunSummary,
    ScenarioSubmissionResponse,
)
from backend.auth import get_current_user
from backend.database import get_database
from backend.llm.ollama_client import (
    OllamaClient,
    OllamaHTTPError,
    OllamaResponseError,
    OllamaUnavailable,
)
from backend.quality import combine_quality
from backend.tools.registry import call_tool, select_tools
from backend.workflow.scenario_analysis import analyze_scenario, build_unavailable_fallback
from backend.workflow.scenario_enhancement import enhance_scenario_text
from db.mongo import StorageError
from db.repository import scenario_runs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")
ollama_client = OllamaClient()

# Local-CPU Ollama runs can exceed Render's HTTP proxy timeout (~300s). Runs that
# do not finish within a synchronous budget keep running in-process, persist to
# scenario_reviews / scenario_runs on completion, and are polled by review id.
_IN_FLIGHT: dict[str, dict] = {}
_IN_FLIGHT_BY_REQUEST: dict[tuple[str, str], str] = {}


def _sync_budget_seconds() -> float:
    try:
        value = float(os.getenv("SCENARIO_SYNC_BUDGET_SECONDS", "120"))
    except ValueError:
        value = 120.0
    return max(1.0, min(240.0, value))


def _running_submission(
    review_oid: ObjectId,
    scenario: str,
    run_id: str,
) -> ScenarioSubmissionResponse:
    return ScenarioSubmissionResponse(
        id=str(review_oid),
        status="running",
        scenario=scenario,
        model=ollama_client.model,
        recommendation=None,
        agents=[],
        requires_approval=True,
        approval_reason=(
            "Local Ollama is still running this analysis. "
            "The result will appear automatically once it finishes."
        ),
        run_id=run_id,
    )


def _scenario_response(review: dict) -> ScenarioSubmissionResponse:
    status_value = review.get("status") or "approved"
    approved = status_value == "approved"
    # Governance gate: AI outputs are user-visible only after approval and
    # only when an administrator has not replaced the recommendation manually.
    show_ai_outputs = approved and review.get("review_action") != "manual"
    neutral_label = "manual" if approved else status_value
    return ScenarioSubmissionResponse(
        id=str(review["_id"]),
        status=status_value,
        processing_status=review.get("processing_status") or status_value,
        original_scenario=review.get("original_scenario") or review["scenario"],
        enhanced_scenario=review.get("enhanced_scenario") or review["scenario"],
        scenario=review["scenario"],
        model=review["model"],
        model_usage=(
            review.get("model_usage") or {}
            if show_ai_outputs
            else {}
        ),
        recommendation=review["final_recommendation"] if approved else None,
        agents=review["agents"] if show_ai_outputs else [],
        # Status is authoritative; a stale requires_approval flag cannot
        # contradict an already-approved/pending review.
        requires_approval=(
            not approved
            or (
                bool(review.get("requires_approval"))
                and bool(review.get("approval_reason"))
                and approved
                and review.get("review_action") == "manual"
            )
        ),
        approval_reason=review.get("approval_reason"),
        review_action=review.get("review_action"),
        reviewed_by_username=review.get("reviewed_by_username"),
        reviewed_at=review.get("reviewed_at"),
        run_id=review.get("run_id"),
        memory_used=review.get("memory_used", []),
        memory_matches=review.get("memory_matches", []),
        evidence=(review.get("evidence") or {}) if show_ai_outputs else {},
        decision_outcome=(
            review.get("decision_outcome", "final")
            if show_ai_outputs
            else neutral_label
        ),
        confidence=(
            review.get("confidence", "medium") if show_ai_outputs else neutral_label
        ),
        report=(review.get("report") or {}) if show_ai_outputs else {},
        validation=review.get("validation") or [] if show_ai_outputs else [],
        agent_statuses=review.get("agent_statuses") or [] if show_ai_outputs else [],
        scenario_id=review.get("scenario_id", ""),
        execution_id=review.get("execution_id", ""),
        confidence_assessment=(
            review.get("confidence_assessment") or {} if show_ai_outputs else {}
        ),
    )


def _cached_scenario_response(run: dict) -> ScenarioSubmissionResponse:
    return ScenarioSubmissionResponse(
        id=str(run.get("review_id") or run.get("run_id") or ""),
        status="approved",
        processing_status=run.get("processing_status") or "completed",
        original_scenario=run.get("original_scenario") or run["scenario"],
        enhanced_scenario=run.get("enhanced_scenario") or run["scenario"],
        scenario=run["scenario"],
        model=run.get("model", ""),
        model_usage=run.get("model_usage", {}),
        recommendation=run.get("recommendation"),
        agents=run.get("agents", []),
        requires_approval=False,
        approval_reason=None,
        review_action=run.get("review_action"),
        reviewed_by_username=run.get("reviewed_by_username"),
        reviewed_at=run.get("reviewed_at"),
        run_id=run.get("run_id"),
        memory_used=run.get("memory_used", []),
        memory_matches=run.get("memory_matches", []),
        evidence=run.get("evidence", {}),
        decision_outcome=run.get("decision_outcome", "final"),
        confidence=run.get("confidence", "medium"),
        report=run.get("report", {}),
        validation=run.get("validation", []),
        agent_statuses=run.get("agent_statuses", []),
        scenario_id=run.get("scenario_id", ""),
        execution_id=run.get("execution_id", ""),
        confidence_assessment=run.get("confidence_assessment", {}),
    )


@router.get("/agents", response_model=list[AgentProfileResponse])
def list_agents() -> list[AgentProfileResponse]:
    return [
        AgentProfileResponse(id=role.id, name=role.name, focus=role.focus)
        for role in AGENT_ROLES
    ]


@router.post("/scenarios/enhance", response_model=ScenarioEnhanceResponse)
async def enhance_scenario_route(
    request: ScenarioAnalysisRequest,
    user: dict[str, str] = Depends(get_current_user),
) -> ScenarioEnhanceResponse:
    """Rewrite a scenario clearly without adding facts or recommending a decision."""
    del user  # Authenticated endpoint; no user-specific storage is needed.
    try:
        enhanced = await enhance_scenario_text(request.scenario, ollama_client)
    except OllamaUnavailable as error:
        return ScenarioEnhanceResponse(
            enhanced_scenario=request.scenario,
            model="inference-unavailable",
            note=f"AI enhancement is unavailable: {error}",
        )
    except OllamaHTTPError as error:
        return ScenarioEnhanceResponse(
            enhanced_scenario=request.scenario,
            model="inference-unavailable",
            note=f"Ollama returned HTTP {error.status_code}.",
        )
    except OllamaResponseError as error:
        return ScenarioEnhanceResponse(
            enhanced_scenario=request.scenario,
            model="inference-unavailable",
            note=f"AI enhancement returned no usable response: {error}",
        )

    return ScenarioEnhanceResponse(**enhanced, model=ollama_client.model)


@router.post(
    "/scenarios/analyze",
    response_model=ScenarioSubmissionResponse,
)
async def analyze_scenario_route(
    request: ScenarioAnalysisRequest,
    database: Database = Depends(get_database),
    user: dict[str, str] = Depends(get_current_user),
) -> ScenarioSubmissionResponse:
    request_id = request.request_id
    if request_id:
        # Replay a previous submission instead of paying for the agent pipeline
        # again. The user filter prevents one account replaying another's run.
        try:
            existing = await run_in_threadpool(
                database["scenario_reviews"].find_one,
                {"user_id": user["id"], "request_id": request_id},
            )
            if existing is not None:
                return _scenario_response(existing)
        except PyMongoError as error:
            logger.warning("Idempotency lookup failed: %s", error)

    if request_id:
        inflight_id = _IN_FLIGHT_BY_REQUEST.get((user["id"], request_id))
        entry = _IN_FLIGHT.get(inflight_id) if inflight_id else None
        if entry is not None and not entry["task"].done() and not entry.get("error"):
            return _running_submission(
                entry["review_oid"], request.scenario, entry["run_id"]
            )

    started = time.perf_counter()
    relevant_runs: list[dict] = []
    research_tool = next(
        (
            tool
            for tool in select_tools("research")
            if tool.name == "search_approved_decisions"
        ),
        None,
    )
    if research_tool is not None:
        tool_result = await run_in_threadpool(
            call_tool,
            "research",
            research_tool.name,
            scenario=request.scenario,
            user_id=user["id"],
        )
        if tool_result.success and isinstance(tool_result.data, list):
            relevant_runs = tool_result.data
        else:
            logger.warning(
                "Research memory tool unavailable: tool=%s error=%s",
                tool_result.tool_name,
                tool_result.error,
            )

    review_oid = ObjectId()
    run_id = scenario_runs.new_run_id()
    task = asyncio.create_task(
        _execute_and_store_analysis(
            scenario=request.scenario,
            request_id=request_id,
            database=database,
            user=user,
            relevant_runs=relevant_runs,
            review_oid=review_oid,
            run_id=run_id,
            started=started,
        )
    )
    inflight_key = str(review_oid)
    _IN_FLIGHT[inflight_key] = {
        "task": task,
        "review_oid": review_oid,
        "run_id": run_id,
        "user_id": user["id"],
        "scenario": request.scenario,
        "error": None,
    }
    if request_id:
        _IN_FLIGHT_BY_REQUEST[(user["id"], request_id)] = inflight_key

    def _cleanup(done_task: asyncio.Task) -> None:
        current = _IN_FLIGHT.get(inflight_key)
        if current is None or current["task"] is not done_task:
            return
        if done_task.cancelled():
            _IN_FLIGHT.pop(inflight_key, None)
            if request_id:
                _IN_FLIGHT_BY_REQUEST.pop((user["id"], request_id), None)
            return
        error = done_task.exception()
        if error is None:
            # Persisted to MongoDB; polling reads it from scenario_reviews now.
            _IN_FLIGHT.pop(inflight_key, None)
            if request_id:
                _IN_FLIGHT_BY_REQUEST.pop((user["id"], request_id), None)
        else:
            logger.error("Background scenario analysis failed: %s", error)
            _IN_FLIGHT[inflight_key]["error"] = str(error)
            if request_id:
                _IN_FLIGHT_BY_REQUEST.pop((user["id"], request_id), None)

    task.add_done_callback(_cleanup)

    done, _ = await asyncio.wait({task}, timeout=_sync_budget_seconds())
    if done:
        review_document = task.result()
        return _scenario_response(review_document)

    logger.info(
        "Scenario analysis continuing in background past synchronous budget: id=%s",
        inflight_key,
    )
    return _running_submission(review_oid, request.scenario, run_id)


async def _execute_and_store_analysis(
    *,
    scenario: str,
    request_id: str | None,
    database: Database,
    user: dict[str, str],
    relevant_runs: list[dict],
    review_oid: ObjectId,
    run_id: str,
    started: float,
) -> dict:
    try:
        analysis = await analyze_scenario(
            scenario,
            ollama_client,
            past_runs=relevant_runs,
        )
    except OllamaUnavailable as error:
        analysis = build_unavailable_fallback(scenario, str(error))
    except OllamaHTTPError as error:
        analysis = build_unavailable_fallback(
            scenario,
            f"Ollama returned HTTP {error.status_code}.",
        )
    except OllamaResponseError as error:
        analysis = build_unavailable_fallback(scenario, str(error))
    except Exception as error:
        logger.exception("Unexpected AI workflow failure for scenario: %s", error)
        analysis = build_unavailable_fallback(
            scenario,
            f"The AI workflow failed: {type(error).__name__}.",
        )

    duration_ms = round((time.perf_counter() - started) * 1000)
    memory_used = [run["run_id"] for run in relevant_runs]
    memory_matches = [
        {
            "run_id": run.get("run_id"),
            "scenario": run.get("scenario", ""),
            "recommendation": run.get("recommendation", ""),
            "why": run.get("why", ""),
            "overlap": run.get("overlap", []),
            "created_at": run.get("created_at"),
        }
        for run in relevant_runs
    ]
    review_status = "pending_review" if analysis.requires_approval else "approved"
    final_recommendation = (
        None if analysis.requires_approval else analysis.recommendation
    )
    review_document = {
        "_id": review_oid,
        "user_id": user["id"],
        "username": user["username"],
        "original_scenario": scenario,
        "enhanced_scenario": scenario if analysis.scenario == scenario else analysis.scenario,
        "scenario": analysis.scenario,
        "model": analysis.model,
        "model_usage": getattr(analysis, "model_usage", {}),
        "draft_recommendation": analysis.recommendation,
        "final_recommendation": final_recommendation,
        "agents": [agent.model_dump() for agent in analysis.agents],
        "status": review_status,
        "requires_approval": analysis.requires_approval,
        "approval_reason": analysis.approval_reason,
        "run_id": run_id,
        "memory_used": memory_used,
        "memory_matches": memory_matches,
        "evidence": analysis.evidence.model_dump(),
        "report": analysis.report,
        "validation": [v.model_dump() for v in analysis.validation],
        "agent_statuses": [s.model_dump() for s in analysis.agent_statuses],
        "decision_outcome": analysis.decision_outcome,
        "confidence": analysis.confidence,
        "scenario_id": analysis.scenario_id,
        "execution_id": analysis.execution_id,
        "scenario_understanding": getattr(analysis, "scenario_understanding", {}) or {},
        "confidence_assessment": analysis.confidence_assessment.model_dump(),
        "executive_summary": (analysis.report or {}).get("executive_summary", ""),
        "risk_assessments": (
            (analysis.report or {}).get("risk_assessment")
            or (analysis.report or {}).get("risk_assessments")
            or []
        ),
        "supporting_reasoning": (
            (analysis.report or {}).get("decision_justification", "")
        ),
        "recommended_actions": (
            (analysis.report or {}).get("implementation_roadmap")
            or (analysis.report or {}).get("recommended_actions")
            or []
        ),
        "processing_status": review_status,
        "updated_at": datetime.now(timezone.utc),
        "audit_log": [
            {
                "action": "submitted",
                "actor_id": user["id"],
                "actor_username": user["username"],
                "note": analysis.approval_reason or "",
                "from_status": "",
                "to_status": review_status,
                "timestamp": datetime.now(timezone.utc),
            }
        ],
        "created_at": datetime.now(timezone.utc),
    }
    if request_id:
        review_document["request_id"] = request_id

    # Reserve the review first. A duplicate request_id therefore fails before
    # a second run is stored, and a run-storage failure can be compensated.
    try:
        insert_result = await run_in_threadpool(
            database["scenario_reviews"].insert_one,
            review_document,
        )
    except DuplicateKeyError:
        existing = await run_in_threadpool(
            database["scenario_reviews"].find_one,
            {"user_id": user["id"], "request_id": request_id},
        )
        if existing is not None:
            return existing
        raise HTTPException(
            status_code=409,
            detail="Duplicate submission. Retry with a new request_id.",
        )
    except PyMongoError as error:
        logger.exception("Could not create the scenario review")
        raise HTTPException(
            status_code=503,
            detail=f"The analysis finished but the review could not be saved ({error}).",
        ) from error

    try:
        await run_in_threadpool(
            scenario_runs.save_scenario_run,
            analysis,
            duration_ms=duration_ms,
            memory_used=memory_used,
            memory_matches=memory_matches,
            original_scenario=scenario,
            enhanced_scenario=analysis.scenario,
            user_id=user["id"],
            username=user["username"],
            review_status=review_status,
            approval_reason=analysis.approval_reason,
            requires_approval=analysis.requires_approval,
            review_id=str(review_oid),
            run_id=run_id,
        )
    except (StorageError, PyMongoError) as error:
        logger.exception("Could not save the scenario run to MongoDB")
        try:
            await run_in_threadpool(
                database["scenario_reviews"].delete_one,
                {"_id": insert_result.inserted_id},
            )
        except PyMongoError:
            logger.exception("Could not remove the orphaned review after storage failure")
        raise HTTPException(
            status_code=503,
            detail=(
                "The analysis finished but could not be saved to MongoDB. "
                f"Check that MongoDB is running ({error})."
            ),
        ) from error

    return review_document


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
    if review is not None:
        return _scenario_response(review)

    entry = _IN_FLIGHT.get(scenario_id)
    if entry is not None and entry.get("user_id") == user["id"]:
        if entry.get("error"):
            raise HTTPException(
                status_code=503,
                detail=f"Scenario analysis could not be completed: {entry['error']}",
            )
        return _running_submission(
            entry["review_oid"], entry["scenario"], entry["run_id"]
        )

    raise HTTPException(status_code=404, detail="Scenario not found.")


@router.get("/runs", response_model=list[ScenarioRunSummary])
def list_scenario_runs_route(
    limit: int = Query(default=20, ge=1, le=100),
    skip: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=200),
    user: dict[str, str] = Depends(get_current_user),
) -> list[ScenarioRunSummary]:
    try:
        documents = scenario_runs.list_scenario_runs(
            limit=limit,
            skip=skip,
            query=q,
            user_id=user["id"],
        )
    except (StorageError, PyMongoError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB is unavailable: {error}",
        ) from error
    return [ScenarioRunSummary(**document) for document in documents]


@router.get("/runs/stats")
def scenario_run_stats(
    user: dict[str, str] = Depends(get_current_user),
) -> dict[str, int]:
    try:
        return {"total_runs": scenario_runs.count_scenario_runs(user_id=user["id"])}
    except (StorageError, PyMongoError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB is unavailable: {error}",
        ) from error


@router.get("/runs/quality")
def scenario_run_quality(
    database: Database = Depends(get_database),
    user: dict[str, str] = Depends(get_current_user),
) -> dict[str, object]:
    """Quality indicators from the signed-in user's feedback and reviews."""
    try:
        run_stats = scenario_runs.get_quality_stats(user_id=user["id"])
        reviews = list(
            database["scenario_reviews"].find(
                {"user_id": user["id"]},
                {
                    "_id": 0,
                    "status": 1,
                    "approval_reason": 1,
                    "review_action": 1,
                    "created_at": 1,
                    "reviewed_at": 1,
                },
            )
        )
    except (StorageError, PyMongoError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB is unavailable: {error}",
        ) from error
    return combine_quality(run_stats, reviews)


@router.get("/runs/{run_id}", response_model=ScenarioRunDetail)
def get_scenario_run_route(
    run_id: str,
    user: dict[str, str] = Depends(get_current_user),
) -> ScenarioRunDetail:
    try:
        document = scenario_runs.get_scenario_run(run_id, user_id=user["id"])
    except (StorageError, PyMongoError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB is unavailable: {error}",
        ) from error
    if document is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' was not found.")
    return ScenarioRunDetail(**document)


@router.post("/runs/{run_id}/feedback", response_model=ScenarioRunDetail)
def save_run_feedback_route(
    run_id: str,
    request: RunFeedbackRequest,
    user: dict[str, str] = Depends(get_current_user),
) -> ScenarioRunDetail:
    try:
        existing = scenario_runs.get_scenario_run(run_id, user_id=user["id"])
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' was not found.")
        if existing.get("status") != "approved":
            raise HTTPException(
                status_code=409,
                detail="Feedback is only available after an administrator approves the recommendation.",
            )
        document = scenario_runs.set_run_feedback(
            run_id,
            user_id=user["id"],
            helpful=request.helpful,
            note=request.note,
            outcome=request.outcome,
        )
    except (StorageError, PyMongoError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB is unavailable: {error}",
        ) from error
    if document is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' was not found.")
    return ScenarioRunDetail(**document)
