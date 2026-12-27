import logging
import re
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.database import Database
from pymongo.errors import PyMongoError

from backend.auth import require_admin
from backend.api.schemas.scenarios import (
    AdminReviewItem,
    ReviewActionRequest,
    ReviewActionResponse,
    ReviewCommentRequest,
    ReviewHistory,
    ReviewStatus,
)
from backend.database import get_database
from backend.quality import combine_quality
from backend.workflow import progress
from db.mongo import StorageError
from db.repository import scenario_runs, tool_executions


router = APIRouter(prefix="/api/admin", tags=["administration"])
logger = logging.getLogger(__name__)

_OPEN = ("pending_review", "needs_clarification")
# action -> (statuses it is allowed from, resulting status)
_ACTION_TRANSITIONS: dict[str, tuple[tuple[str, ...], str]] = {
    "approve_ai": (_OPEN, "published"),
    "edit_approve": (_OPEN, "published"),
    "manual": (_OPEN, "published"),
    "approve": (_OPEN, "approved"),
    "publish": (("approved",), "published"),
    "reject": ((*_OPEN, "approved"), "rejected"),
    "request_clarification": (("pending_review",), "needs_clarification"),
    "reopen": (("approved", "rejected", "published"), "pending_review"),
}
_EVENTS = {
    "published": "review_published",
    "approved": "review_approved",
    "rejected": "review_rejected",
    "needs_clarification": "review_clarification_requested",
    "pending_review": "review_reopened",
}
_COMMENT_KINDS = {"reject": "rejection_reason", "request_clarification": "clarification_request"}


def _find_review(database: Database, review_id: str) -> dict[str, Any]:
    review = (
        database["scenario_reviews"].find_one({"_id": ObjectId(review_id)})
        if ObjectId.is_valid(review_id) else None
    )
    if review is None:
        raise HTTPException(status_code=404, detail="Review not found.")
    return review


def _to_admin_review_item(review: dict[str, Any]) -> AdminReviewItem:
    return AdminReviewItem(
        id=str(review["_id"]),
        username=review["username"],
        scenario=review["scenario"],
        model=review["model"],
        status=scenario_runs.review_status_of({"status": "pending_review", **review}),
        run_id=review.get("run_id"),
        draft_recommendation=review["draft_recommendation"],
        final_recommendation=review.get("final_recommendation"),
        agents=review["agents"],
        approval_reason=review.get("approval_reason")
        or ("Direct auto-approved run." if not review.get("review_action") and review.get("status") in ("approved", "published") else "Administrator review was requested."),
        review_action=review.get("review_action"),
        reviewed_by_username=review.get("reviewed_by_username"),
        reviewed_at=review.get("reviewed_at"),
        audit_log=review.get("audit_log") or [],
        comments=review.get("comments") or [],
        version=len(scenario_runs.review_versions(review)),
        created_at=review["created_at"],
        evidence=review.get("evidence") or {},
        report=review.get("report") or {},
        decision_outcome=review.get("decision_outcome", "final"),
        confidence=review.get("confidence", "medium"),
        scenario_id=review.get("scenario_id", ""),
        execution_id=review.get("execution_id", ""),
    )


@router.get("/reviews", response_model=list[AdminReviewItem])
def list_pending_reviews(
    status_filter: ReviewStatus | Literal["all"] = Query(default="pending_review", alias="status"),
    q: str | None = Query(default=None, max_length=200),
    reviewer: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=200),
    database: Database = Depends(get_database),
    _admin: dict[str, str] = Depends(require_admin),
) -> list[AdminReviewItem]:
    clauses: list[dict[str, Any]] = []
    if status_filter != "all":
        clauses.append(scenario_runs.status_filter(status_filter))
    if isinstance(reviewer, str) and reviewer.strip():
        clauses.append({"audit_log": {"$elemMatch": {
            "actor_username": reviewer.strip(), "action": {"$ne": "submitted"}}}})
    if q and q.strip():
        pattern = re.escape(q.strip())
        fields = ("username", "scenario", "run_id", "approval_reason", "comments.body")
        clauses.append({"$or": [{name: {"$regex": pattern, "$options": "i"}} for name in fields]})
    filters = {"$and": clauses} if clauses else {}

    sort_order = (
        [("created_at", ASCENDING)]
        if status_filter == "pending_review"
        else [("reviewed_at", DESCENDING), ("created_at", DESCENDING)]
    )
    reviews = database["scenario_reviews"].find(filters).sort(sort_order).limit(limit)
    return [_to_admin_review_item(review) for review in reviews]


@router.get("/reviews/counts")
def review_status_counts(
    database: Database = Depends(get_database),
    _admin: dict[str, str] = Depends(require_admin),
) -> dict[str, int]:
    collection = database["scenario_reviews"]
    return {
        name: collection.count_documents(scenario_runs.status_filter(name))
        for name in scenario_runs.REVIEW_STATUSES
    }


@router.get("/reviews/{review_id}/history", response_model=ReviewHistory)
def get_review_history(
    review_id: str,
    database: Database = Depends(get_database),
    _admin: dict[str, str] = Depends(require_admin),
) -> ReviewHistory:
    review = _find_review(database, review_id)
    return ReviewHistory(
        id=review_id,
        status=scenario_runs.review_status_of(review),
        comments=review.get("comments") or [],
        audit_log=review.get("audit_log") or [],
        versions=scenario_runs.review_versions(review),
    )


@router.post("/reviews/{review_id}/comments", response_model=ReviewHistory)
def add_review_comment(
    review_id: str,
    request: ReviewCommentRequest,
    database: Database = Depends(get_database),
    admin: dict[str, str] = Depends(require_admin),
) -> ReviewHistory:
    review = _find_review(database, review_id)
    current = scenario_runs.review_status_of(review)
    now = datetime.now(timezone.utc)
    database["scenario_reviews"].update_one(
        {"_id": review["_id"]},
        {"$push": {
            "comments": {
                "id": uuid4().hex, "kind": "comment", "body": request.body,
                "author_id": admin["id"], "author_username": admin["username"],
                "author_role": "admin", "shared": request.shared, "created_at": now,
            },
            "audit_log": {
                "action": "comment", "actor_id": admin["id"],
                "actor_username": admin["username"], "from_status": current,
                "to_status": current, "reason": request.body, "timestamp": now,
            },
        }},
    )
    return get_review_history(review_id, database, admin)


@router.get("/quality")
def admin_quality_overview(
    database: Database = Depends(get_database),
    _admin: dict[str, str] = Depends(require_admin),
) -> dict[str, object]:
    """Global quality and governance overview across all users."""
    try:
        run_stats = scenario_runs.get_quality_stats()
        reviews = list(
            database["scenario_reviews"].find(
                {},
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


@router.post(
    "/reviews/{review_id}/publish",
    response_model=ReviewActionResponse,
)
@router.post("/reviews/{review_id}/actions", response_model=ReviewActionResponse)
def publish_review(
    review_id: str,
    action: ReviewActionRequest,
    database: Database = Depends(get_database),
    admin: dict[str, str] = Depends(require_admin),
) -> ReviewActionResponse:
    """Apply one lifecycle action. ``/publish`` is kept for existing clients."""
    review = _find_review(database, review_id)
    try:
        with scenario_runs.review_lock(database["scenario_reviews"], review["_id"]):
            # Read again: the review may have changed before the lock was taken.
            return _apply_action(_find_review(database, review_id), action, database, admin)
    except scenario_runs.ReviewBusy as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


def _apply_action(
    review: dict[str, Any],
    action: ReviewActionRequest,
    database: Database,
    admin: dict[str, str],
) -> ReviewActionResponse:
    review_id = str(review["_id"])
    current_status = scenario_runs.review_status_of(review)
    allowed_from, target_status = _ACTION_TRANSITIONS[action.action]
    if current_status not in allowed_from:
        detail = (
            "This review is no longer pending."
            if allowed_from == _OPEN
            else f"'{action.action}' is not allowed while the review is {current_status.replace('_', ' ')}."
        )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)

    versions = scenario_runs.review_versions(review)
    if action.expected_version is not None and action.expected_version != len(versions):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This review changed since you opened it. Refresh and try again.",
        )

    draft = review.get("draft_recommendation") or ""
    released = target_status == "published"
    # ``recommendation`` is what becomes the decision text; only approvals set it.
    recommendation: str | None = None
    review_action: str | None = None
    if action.action == "approve_ai":
        recommendation, review_action = draft, "approve_ai"
    elif action.action in {"edit_approve", "manual"}:
        recommendation, review_action = action.recommendation, action.action
    elif action.action == "approve":
        recommendation = action.recommendation or draft
        review_action = "edit_approve" if recommendation != draft else "approve_ai"
    elif action.action == "publish":
        recommendation = review.get("final_recommendation") or draft
        review_action = review.get("review_action") or "approve_ai"

    note = action.reason if action.action in _COMMENT_KINDS else ""
    version = len(versions) + 1
    now = datetime.now(timezone.utc)
    audit_entry = {
        "action": action.action,
        "actor_id": admin["id"],
        "actor_username": admin["username"],
        "from_status": current_status,
        "to_status": target_status,
        "reason": action.reason,
        "version": version,
        "timestamp": now,
    }

    run_id = review.get("run_id")
    if run_id:
        # AI output is restored from the review, because an earlier manual
        # publication removes it from the run.
        content: dict[str, Any] = {}
        if released and review_action != "manual":
            content = {key: review[key] for key in ("agents", "report", "evidence") if key in review}
            if "agents" in content:
                content["agent_count"] = len(content["agents"])
        if action.action == "reopen":
            content["approval_reason"] = review.get("approval_reason") or "Reopened for review."
        run_text = recommendation if released else None
        # Run history must reflect the governance decision before the review is
        # marked published. Persistence failures are surfaced, never swallowed.
        try:
            published = scenario_runs.publish_run_review(
                run_id,
                review_action=review_action,
                recommendation=run_text,
                review_status=target_status,
                review_note=note,
                reviewed_by_username=admin["username"],
                reviewed_at=now,
                content=content,
            )
        except (StorageError, PyMongoError) as error:
            logger.exception("Could not update run history for review %s", review_id)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Review was not published because run history could not be "
                    f"updated ({error})."
                ),
            ) from error
        if not published:
            logger.warning("Run %s was not found while publishing review %s", run_id, review_id)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Review was not published because its run history record was missing.",
            )

        # Also update in the app database in case it uses a different Mongo DB.
        try:
            run_updates: dict[str, Any] = {
                "review_status": target_status,
                "review_action": review_action,
                "review_note": note,
                "awaiting_publication": target_status == "approved",
                "reviewed_by_username": admin["username"],
                "reviewed_at": now,
                **content,
            }
            if run_text is not None:
                run_updates["recommendation"] = run_text
            if released and review_action == "manual":
                run_updates.update(agents=[], agent_count=0, report={})
            result = database["scenario_runs"].update_one(
                {"run_id": run_id},
                {"$set": run_updates},
            )
            if getattr(result, "matched_count", 1) == 0:
                logger.warning(
                    "Review %s published but run %s was absent from the app database",
                    review_id,
                    run_id,
                )
        except PyMongoError as error:
            logger.exception("Could not mirror review %s in the app database", review_id)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Review was not published because the app run history could "
                    f"not be updated ({error})."
                ),
            ) from error

    previous_text = versions[-1].get("recommendation") or draft
    snapshot = scenario_runs.version_snapshot(
        review, version=version, action=action.action, status=target_status,
        recommendation=recommendation or previous_text, actor_username=admin["username"],
        at=now, reason=action.reason,
        source={"manual": "manual", "edit_approve": "edited", "approve_ai": "ai"}.get(
            review_action, versions[-1].get("source", "ai")),
    )
    pushes: dict[str, Any] = {
        "audit_log": audit_entry,
        # Older records get their rebuilt versions stored with the first change.
        "versions": snapshot if review.get("versions") else {"$each": [*versions, snapshot]},
    }
    if note:
        pushes["comments"] = {
            "id": uuid4().hex, "kind": _COMMENT_KINDS[action.action], "body": note,
            "author_id": admin["id"], "author_username": admin["username"],
            "author_role": "admin", "shared": True, "created_at": now,
        }

    updated = database["scenario_reviews"].find_one_and_update(
        {
            "_id": review["_id"],
            "status": review.get("status"),
        },
        {
            "$set": {
                "status": target_status,
                "awaiting_publication": target_status == "approved",
                # A held approval keeps its text here; it is shown only once published.
                "final_recommendation": recommendation,
                "reviewed_by": admin["id"],
                "reviewed_by_username": admin["username"],
                "reviewed_at": now,
                "review_action": review_action,
                "review_note": note,
            },
            "$push": pushes,
        },
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This review was already completed.",
        )

    if run_id:
        progress.review_published(str(review.get("user_id") or ""), run_id, _EVENTS[target_status])

    return ReviewActionResponse(
        id=str(updated["_id"]),
        status=target_status,
        review_action=action.action,
        recommendation=updated.get("final_recommendation"),
    )


@router.get("/tool-executions")
def list_all_tool_executions(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    agent: str = Query("", max_length=100),
    tool: str = Query("", max_length=100),
    status_filter: str = Query("", alias="status", pattern="^(running|completed|failed|retried)?$"),
    username: str = Query("", max_length=100),
    _admin: dict[str, str] = Depends(require_admin),
) -> dict:
    try:
        return tool_executions.query(None, page=page, page_size=page_size, agent=agent,
                                     tool=tool, status=status_filter, username=username)
    except (StorageError, PyMongoError) as error:
        raise HTTPException(status_code=503, detail="Tool history is unavailable.") from error


@router.get("/tool-executions/{record_id}")
def get_any_tool_execution(
    record_id: str,
    database: Database = Depends(get_database),
    _admin: dict[str, str] = Depends(require_admin),
) -> dict:
    try:
        record = tool_executions.get_one(record_id, None, database["scenario_reviews"])
    except (StorageError, PyMongoError) as error:
        raise HTTPException(status_code=503, detail="Tool history is unavailable.") from error
    if record is None:
        raise HTTPException(status_code=404, detail="Execution not found.")
    return record
