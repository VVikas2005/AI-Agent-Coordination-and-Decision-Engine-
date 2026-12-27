import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from uuid import uuid4

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError
from starlette.concurrency import run_in_threadpool

from backend.workflow import progress
from backend.agents.roles import AGENT_ROLES
from backend.api.schemas.scenarios import (
    AgentProfileResponse,
    ClarificationResponseRequest,
    ReviewHistory,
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
from backend.workflow.orchestration import AgentTimeout
from backend.workflow.scenario_analysis import analyze_scenario
from backend.workflow.scenario_enhancement import enhance_scenario_text
from db.mongo import StorageError
from db.repository import scenario_runs, tool_executions

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")
ollama_client = OllamaClient()
# Submissions still running in this process, so one request id never runs twice.
_in_flight: set[tuple[str, str]] = set()
# A stream is closed after this long and the client reconnects, which also keeps
# open streams from delaying a server shutdown for long.
STREAM_SECONDS = 25


def _scenario_response(review: dict) -> ScenarioSubmissionResponse:
    status_value = scenario_runs.review_status_of(review)
    approved = status_value == "published"
    # Governance gate: AI outputs are user-visible only after approval and
    # only when an administrator has not replaced the recommendation manually.
    show_ai_outputs = approved and review.get("review_action") != "manual"
    neutral_label = "manual" if approved else status_value
    return ScenarioSubmissionResponse(
        id=str(review["_id"]),
        status=status_value,
        scenario=review["scenario"],
        model=review["model"],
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
        review_note=review.get("review_note"),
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
        workflow=(review.get("workflow") or {}) if show_ai_outputs else {},
        scenario_id=review.get("scenario_id", ""),
        execution_id=review.get("execution_id", ""),
        confidence_assessment=(
            review.get("confidence_assessment") or {} if show_ai_outputs else {}
        ),
    )


@router.get("/tool-executions")
def list_tool_executions(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    agent: str = Query("", max_length=100),
    tool: str = Query("", max_length=100),
    status: str = Query("", pattern="^(running|completed|failed|retried)?$"),
    user: dict[str, str] = Depends(get_current_user),
) -> dict:
    try:
        return tool_executions.query(user["id"], page=page, page_size=page_size,
                                     agent=agent, tool=tool, status=status)
    except (StorageError, PyMongoError) as error:
        raise HTTPException(status_code=503, detail="Tool history is unavailable.") from error


@router.get("/tool-executions/{record_id}")
def get_tool_execution(
    record_id: str,
    database: Database = Depends(get_database),
    user: dict[str, str] = Depends(get_current_user),
) -> dict:
    try:
        record = tool_executions.get_one(record_id, user["id"], database["scenario_reviews"])
    except (StorageError, PyMongoError) as error:
        raise HTTPException(status_code=503, detail="Tool history is unavailable.") from error
    if record is None:
        raise HTTPException(status_code=404, detail="Execution not found.")
    return record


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
    # The result goes straight back to its author, so it is not behind the review gate.
    tool_executions.begin(user["id"], user["username"], gated=False)
    tool_executions.set_agent("Scenario enhancer")
    try:
        enhanced = await enhance_scenario_text(request.scenario, ollama_client)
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
    key = (user["id"], request.request_id) if request.request_id else None
    if key in _in_flight:
        raise HTTPException(status_code=409, detail="This analysis is already running.")
    if key:
        _in_flight.add(key)
    try:
        try:
            response = await _analyze_and_save(request, database, user)
        except asyncio.CancelledError:
            progress.close("interrupted", "The server stopped before the analysis finished.")
            raise
        except HTTPException as error:
            progress.close("failed", str(error.detail))
            await progress.flush()
            raise
        except Exception:
            progress.close("failed", "The analysis stopped unexpectedly.")
            await progress.flush()
            raise
        progress.close("completed", run_id=getattr(response, "run_id", None))
        await progress.flush()
        return response
    finally:
        _in_flight.discard(key)


async def _analyze_and_save(
    request: ScenarioAnalysisRequest,
    database: Database,
    user: dict[str, str],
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

    try:
        await progress.open_execution(user["id"], request_id or uuid4().hex, request.scenario)
    except progress.ExecutionBusy as error:
        raise HTTPException(status_code=409, detail="This analysis is already running.") from error
    tool_executions.begin(user["id"], user["username"])
    started = time.perf_counter()
    relevant_runs: list[dict] = []
    try:
        with tool_executions.call("search_past_runs", "workflow", {"scenario": request.scenario, "limit": 3}) as record:
            relevant_runs = await run_in_threadpool(
                scenario_runs.find_relevant_runs,
                request.scenario,
                limit=3,
                user_id=user["id"],
            )
            record["output"] = [{"run_id": r.get("run_id"), "why": r.get("why")} for r in relevant_runs]
    except StorageError as error:
        logger.warning("Long-term memory lookup failed: %s", error)

    try:
        analysis = await analyze_scenario(
            request.scenario,
            ollama_client,
            past_runs=relevant_runs,
        )
    except AgentTimeout as error:
        raise HTTPException(status_code=504, detail=str(error)) from error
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
    review_oid = ObjectId()
    run_id = scenario_runs.new_run_id()
    final_recommendation = (
        None if analysis.requires_approval else analysis.recommendation
    )
    review_document = {
        "_id": review_oid,
        "user_id": user["id"],
        "username": user["username"],
        "scenario": analysis.scenario,
        "model": analysis.model,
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
        "workflow": analysis.workflow,
        "decision_outcome": analysis.decision_outcome,
        "confidence": analysis.confidence,
        "scenario_id": analysis.scenario_id,
        "execution_id": analysis.execution_id,
        "confidence_assessment": analysis.confidence_assessment.model_dump(),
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
    review_document["versions"] = [scenario_runs.version_snapshot(
        review_document, version=1, action="submitted",
        status=scenario_runs.effective_status(review_status),
        recommendation=analysis.recommendation, actor_username=user["username"],
        at=review_document["created_at"],
    )]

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
            return _scenario_response(existing)
        raise HTTPException(
            status_code=409,
            detail="Duplicate submission. Retry with a new request_id.",
        )
    except PyMongoError as error:
        logger.exception("Could not create the scenario review")
        raise HTTPException(
            status_code=503,
            detail="The analysis finished but the review could not be saved. Check that MongoDB is running.",
        ) from error

    tool_executions.link_run(run_id)

    try:
        await run_in_threadpool(
            scenario_runs.save_scenario_run,
            analysis,
            duration_ms=duration_ms,
            memory_used=memory_used,
            memory_matches=memory_matches,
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
                "Check that MongoDB is running."
            ),
        ) from error

    return _scenario_response(review_document)


def _progress_view(user_id: str, ref: str, database: Database) -> dict:
    """Progress plus the review state; outputs only when the review gate allows."""
    data = progress.snapshot(user_id, ref, include_outputs=True)
    if data.get("status") == "running":
        if data.pop("outputs", None):
            data["withheld"] = True
        return data
    match = [{"request_id": ref}, {"run_id": ref}]
    if data.get("run_id"):
        match.append({"run_id": data["run_id"]})
    review = database["scenario_reviews"].find_one(
        {"user_id": user_id, "$or": match},
        {"status": 1, "review_action": 1, "run_id": 1, "awaiting_publication": 1})
    if review:
        data["review_status"] = scenario_runs.review_status_of(review)
    released = bool(review) and data["review_status"] == "published" and review.get("review_action") != "manual"
    if not released and data.pop("outputs", None):
        data["withheld"] = True
    return data


@router.get("/scenarios/progress/{request_id}")
def get_scenario_progress(
    request_id: str,
    database: Database = Depends(get_database),
    user: dict[str, str] = Depends(get_current_user),
) -> dict:
    try:
        return _progress_view(user["id"], request_id, database)
    except (StorageError, PyMongoError) as error:
        raise HTTPException(status_code=503, detail="Execution history is unavailable.") from error


async def _progress_events(user_id: str, ref: str, database: Database):
    """Server-sent events: the full state each time it changes.

    Sending the whole state makes reconnecting safe: nothing can be missed or
    applied twice.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + STREAM_SECONDS
    sent = None
    with progress.subscribe(user_id) as changed:
        yield "retry: 2000\n\n"
        while True:
            changed.clear()
            try:
                data = await run_in_threadpool(_progress_view, user_id, ref, database)
            except (StorageError, PyMongoError):
                logger.warning("Progress stream lost the database")
                return  # the client reconnects and reports the interruption
            comparable = {key: value for key, value in data.items() if key != "server_time"}
            if comparable != sent:
                sent = comparable
                yield f"event: progress\ndata: {json.dumps(data, default=str)}\n\n"
            status, review = data.get("status"), data.get("review_status")
            if status in {"failed", "interrupted"} or (status != "running" and review in ("published", "rejected")):
                yield "event: end\ndata: {}\n\n"
                return
            remaining = deadline - loop.time()
            if remaining <= 0:
                return
            # Changes made by this process wake the stream at once. The timeout
            # covers other workers and executions orphaned by a restart.
            waiting = review in ("pending_review", "needs_clarification", "approved")
            interval = 10 if progress.is_live(user_id, ref) or waiting else 2
            try:
                await asyncio.wait_for(changed.wait(), min(interval, remaining))
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"


@router.get("/scenarios/progress/{request_id}/stream")
async def stream_scenario_progress(
    request_id: str,
    database: Database = Depends(get_database),
    user: dict[str, str] = Depends(get_current_user),
) -> StreamingResponse:
    return StreamingResponse(
        _progress_events(user["id"], request_id, database),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/scenarios/executions")
def list_scenario_executions(
    limit: int = Query(default=20, ge=1, le=100),
    skip: int = Query(default=0, ge=0),
    user: dict[str, str] = Depends(get_current_user),
) -> list[dict]:
    try:
        return scenario_runs.list_executions(user["id"], limit=limit, skip=skip)
    except (StorageError, PyMongoError) as error:
        raise HTTPException(status_code=503, detail="Execution history is unavailable.") from error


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


# What an owner may read in the audit trail. Internal comments are never listed,
# and reasons are shown only where they were written for the owner.
_OWNER_REASONS = {"reject", "request_clarification", "clarification_response"}


def _owned_review(database: Database, review_id: str, user_id: str) -> dict:
    review = (
        database["scenario_reviews"].find_one({"_id": ObjectId(review_id), "user_id": user_id})
        if ObjectId.is_valid(review_id) else None
    )
    if review is None:
        raise HTTPException(status_code=404, detail="Scenario not found.")
    return review


def _owner_history(review: dict) -> ReviewHistory:
    current = scenario_runs.review_status_of(review)
    versions = []
    # Drafts and withdrawn texts stay hidden: only published versions, and only
    # while the decision is still published.
    for item in scenario_runs.review_versions(review) if current == "published" else []:
        if item["status"] != "published":
            continue
        item = {**item, "reason": ""}
        if item.get("source") == "manual":
            item.update(evidence={}, decision_outcome="", confidence="")
        versions.append(item)
    return ReviewHistory(
        id=str(review["_id"]),
        status=current,
        comments=[c for c in review.get("comments") or [] if c.get("shared")],
        audit_log=[
            {**entry, "actor_id": "",
             "reason": entry.get("reason", "") if entry["action"] in _OWNER_REASONS else ""}
            for entry in review.get("audit_log") or [] if entry["action"] != "comment"
        ],
        versions=versions,
    )


@router.get("/scenarios/{scenario_id}/review", response_model=ReviewHistory)
def get_own_review(
    scenario_id: str,
    database: Database = Depends(get_database),
    user: dict[str, str] = Depends(get_current_user),
) -> ReviewHistory:
    return _owner_history(_owned_review(database, scenario_id, user["id"]))


@router.post("/scenarios/{scenario_id}/clarification", response_model=ReviewHistory)
def answer_clarification(
    scenario_id: str,
    request: ClarificationResponseRequest,
    database: Database = Depends(get_database),
    user: dict[str, str] = Depends(get_current_user),
) -> ReviewHistory:
    """The owner answers a reviewer's question, returning the decision to the queue."""
    reviews = database["scenario_reviews"]
    review = _owned_review(database, scenario_id, user["id"])
    try:
        with scenario_runs.review_lock(reviews, review["_id"]):
            review = _owned_review(database, scenario_id, user["id"])
            if scenario_runs.review_status_of(review) != "needs_clarification":
                raise HTTPException(status_code=409, detail="No clarification is being requested.")
            now = datetime.now(timezone.utc)
            versions = scenario_runs.review_versions(review)
            evidence = dict(review.get("evidence") or {})
            items = list(evidence.get("items") or [])
            items.append({
                "id": f"CLR-{len(versions) + 1}", "claim": request.response,
                "origin": "Clarification response", "status": "USER_PROVIDED",
            })
            evidence["items"] = items
            snapshot = scenario_runs.version_snapshot(
                {**review, "evidence": evidence}, version=len(versions) + 1,
                action="clarification_response", status="pending_review",
                recommendation=versions[-1].get("recommendation", ""),
                actor_username=user["username"], at=now, reason=request.response,
                source=versions[-1].get("source", "ai"),
            )
            # The run is updated first: a failure leaves the request open to retry.
            if review.get("run_id"):
                scenario_runs.set_run_review_status(review["run_id"], "pending_review")
            reviews.update_one({"_id": review["_id"]}, {
                "$set": {"status": "pending_review", "evidence": evidence, "review_note": ""},
                "$push": {
                    "versions": snapshot if review.get("versions") else {"$each": [*versions, snapshot]},
                    "comments": {
                        "id": uuid4().hex, "kind": "clarification_response", "body": request.response,
                        "author_id": user["id"], "author_username": user["username"],
                        "author_role": "user", "shared": True, "created_at": now,
                    },
                    "audit_log": {
                        "action": "clarification_response", "actor_id": user["id"],
                        "actor_username": user["username"], "from_status": "needs_clarification",
                        "to_status": "pending_review", "reason": request.response,
                        "version": len(versions) + 1, "timestamp": now,
                    },
                },
            })
    except scenario_runs.ReviewBusy as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if review.get("run_id"):
        progress.review_published(user["id"], review["run_id"], "clarification_received")
    return _owner_history(_owned_review(database, scenario_id, user["id"]))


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
                    "awaiting_publication": 1,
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
        if existing.get("status") != "published":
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
