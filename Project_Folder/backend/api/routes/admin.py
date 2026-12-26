import logging
import re
from datetime import datetime, timezone
from typing import Any, Literal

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
)
from backend.database import get_database
from backend.quality import combine_quality
from backend.workflow.scenario_analysis import _render_decision, _render_report
from db.mongo import StorageError
from db.repository import scenario_runs


router = APIRouter(prefix="/api/admin", tags=["administration"])
logger = logging.getLogger(__name__)

_ACTION_TRANSITIONS: dict[str, str] = {
    "approve_ai": "approved",
    "edit_approve": "approved",
    "manual": "approved",
}


def _to_admin_review_item(review: dict[str, Any]) -> AdminReviewItem:
    return AdminReviewItem(
        id=str(review["_id"]),
        username=review["username"],
        scenario=review["scenario"],
        model=review["model"],
        status=review.get("status", "pending_review"),
        run_id=review.get("run_id"),
        draft_recommendation=review["draft_recommendation"],
        final_recommendation=review.get("final_recommendation"),
        agents=review["agents"],
        approval_reason=review.get("approval_reason")
        or ("Direct auto-approved run." if review.get("status") == "approved" else "Administrator review was requested."),
        review_action=review.get("review_action"),
        reviewed_by_username=review.get("reviewed_by_username"),
        reviewed_at=review.get("reviewed_at"),
        audit_log=review.get("audit_log") or [],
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
    status_filter: Literal[
"pending_review", "approved", "all"
    ] = Query(default="pending_review", alias="status"),
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=200),
    database: Database = Depends(get_database),
    _admin: dict[str, str] = Depends(require_admin),
) -> list[AdminReviewItem]:
    filters: dict[str, Any] = {}
    if status_filter != "all":
        filters["status"] = status_filter
    if q and q.strip():
        pattern = re.escape(q.strip())
        text_filter = {
            "$or": [
                {"username": {"$regex": pattern, "$options": "i"}},
                {"scenario": {"$regex": pattern, "$options": "i"}},
                {"run_id": {"$regex": pattern, "$options": "i"}},
                {"approval_reason": {"$regex": pattern, "$options": "i"}},
            ]
        }
        filters = {"$and": [filters, text_filter]} if filters else text_filter

    sort_order = (
        [("created_at", ASCENDING)]
        if status_filter == "pending_review"
        else [("reviewed_at", DESCENDING), ("created_at", DESCENDING)]
    )
    reviews = database["scenario_reviews"].find(filters).sort(sort_order).limit(limit)
    return [_to_admin_review_item(review) for review in reviews]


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
def publish_review(
    review_id: str,
    action: ReviewActionRequest,
    database: Database = Depends(get_database),
    admin: dict[str, str] = Depends(require_admin),
) -> ReviewActionResponse:
    if not ObjectId.is_valid(review_id):
        raise HTTPException(status_code=404, detail="Review not found.")

    review = database["scenario_reviews"].find_one({"_id": ObjectId(review_id)})
    if review is None:
        raise HTTPException(status_code=404, detail="Review not found.")
    current_status = review.get("status")
    if current_status != "pending_review":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This review is no longer pending.",
        )

    target_status = _ACTION_TRANSITIONS[action.action]
    if action.action == "approve_ai":
        recommendation: str | None = review["draft_recommendation"]
    elif action.action in {"edit_approve", "manual"}:
        recommendation = action.recommendation
    else:
        recommendation = None

    now = datetime.now(timezone.utc)
    approved_agents: list[dict[str, Any]] | None = None
    approved_report: dict[str, Any] | None = None
    if action.action == "approve_ai":
        approved_agents = [dict(agent) for agent in review.get("agents", [])]
        approved_report = dict(review.get("report") or {})
        decision_agent = next(
            (agent for agent in approved_agents if agent.get("id") == "decision"),
            None,
        )
        if decision_agent and isinstance(decision_agent.get("structured"), dict):
            decision = dict(decision_agent["structured"])
            decision["human_review_required"] = False
            decision["human_review_reason"] = (
                f"Administrator approval completed by {admin['username']}; "
                "the recommendation's stated conditions and mitigations still apply."
            )
            decision["decision_status"] = "approved_by_human"
            decision_agent["structured"] = decision
            decision_agent["analysis"] = _render_decision(decision)
            if approved_report:
                approved_report["final_recommendation"] = (
                    decision.get("decision")
                    or decision.get("selected_option")
                    or approved_report.get("final_recommendation", "")
                )
                approved_report["human_review"] = (
                    f"COMPLETED by {admin['username']} at {now.isoformat()}. "
                    "The recommendation's stated conditions and mitigations still apply."
                )
                recommendation = _render_report(approved_report)
                response_agent = next(
                    (agent for agent in approved_agents if agent.get("id") == "response"),
                    None,
                )
                if response_agent:
                    response_agent["structured"] = approved_report
                    response_agent["analysis"] = _render_report(approved_report)

    audit_entry = {
        "action": action.action,
        "actor_id": admin["id"],
        "actor_username": admin["username"],
        "from_status": current_status,
        "to_status": target_status,
        "timestamp": now,
    }

    run_id = review.get("run_id")
    if run_id:
        persisted_rec = (
            recommendation
            if action.action in {"manual", "edit_approve"}
            else None
        )
        # Run history must reflect the governance decision before the review is
        # marked published. Persistence failures are surfaced, never swallowed.
        try:
            published = scenario_runs.publish_run_review(
                run_id,
                review_action=action.action,
                recommendation=persisted_rec,
                review_status=target_status,
                reviewed_by_username=admin["username"],
                reviewed_at=now,
                agents=approved_agents,
                report=approved_report,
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
                "review_action": action.action,
                "reviewed_by_username": admin["username"],
                "reviewed_at": now,
                "requires_approval": False,
                "approval_reason": "",
            }
            if action.action == "manual" and persisted_rec is not None:
                run_updates["recommendation"] = persisted_rec
                run_updates["agents"] = []
                run_updates["agent_count"] = 0
                run_updates["report"] = {}
            elif action.action == "edit_approve" and persisted_rec is not None:
                run_updates["recommendation"] = persisted_rec
            if approved_agents is not None and approved_report is not None:
                run_updates["agents"] = approved_agents
                run_updates["agent_count"] = len(approved_agents)
                run_updates["report"] = approved_report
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

    updated = database["scenario_reviews"].find_one_and_update(
        {
            "_id": review["_id"],
            "status": "pending_review",
        },
        {
            "$set": {
                "status": target_status,
                "final_recommendation": recommendation,
                "reviewed_by": admin["id"],
                "reviewed_by_username": admin["username"],
                "reviewed_at": now,
                "review_action": action.action,
                "approval_reason": None,
                "requires_approval": False,
                **(
                    {"agents": approved_agents, "report": approved_report}
                    if approved_agents is not None and approved_report is not None
                    else {}
                ),
            },
            "$push": {"audit_log": audit_entry},
        },
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This review was already completed.",
        )

    return ReviewActionResponse(
        id=str(updated["_id"]),
        status=target_status,
        review_action=action.action,
        recommendation=updated.get("final_recommendation"),
    )
