from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo import ASCENDING, ReturnDocument
from pymongo.database import Database

from backend.auth import require_admin
from backend.api.schemas.scenarios import (
    AdminReviewItem,
    ReviewActionRequest,
    ReviewActionResponse,
)
from backend.database import get_database
from db.repository import scenario_runs


router = APIRouter(prefix="/api/admin", tags=["administration"])


@router.get("/reviews", response_model=list[AdminReviewItem])
def list_pending_reviews(
    database: Database = Depends(get_database),
    _admin: dict[str, str] = Depends(require_admin),
) -> list[AdminReviewItem]:
    reviews = database["scenario_reviews"].find(
        {"status": "pending_review"}
    ).sort("created_at", ASCENDING).limit(100)
    return [
        AdminReviewItem(
            id=str(review["_id"]),
            username=review["username"],
            scenario=review["scenario"],
            model=review["model"],
            draft_recommendation=review["draft_recommendation"],
            agents=review["agents"],
            approval_reason=review["approval_reason"]
            or "Administrator review was requested.",
            created_at=review["created_at"],
            evidence=review.get("evidence") or {},
            report=review.get("report") or {},
            decision_outcome=review.get("decision_outcome", "final"),
            confidence=review.get("confidence", "medium"),
            scenario_id=review.get("scenario_id", ""),
            execution_id=review.get("execution_id", ""),
        )
        for review in reviews
    ]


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
    if review.get("status") != "pending_review":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This review is no longer pending.",
        )

    recommendation = (
        review["draft_recommendation"]
        if action.action == "approve_ai"
        else action.recommendation
    )
    updated = database["scenario_reviews"].find_one_and_update(
        {"_id": review["_id"], "status": "pending_review"},
        {
            "$set": {
                "status": "approved",
                "final_recommendation": recommendation,
                "reviewed_by": admin["id"],
                "reviewed_at": datetime.now(timezone.utc),
                "review_action": action.action,
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This review was already completed.",
        )

    run_id = updated.get("run_id")
    if run_id:
        manual_rec = recommendation if action.action == "manual" else None
        # Update stored run so history and long-term memory reflect the published decision.
        try:
            scenario_runs.publish_run_review(
                run_id,
                review_action=action.action,
                recommendation=manual_rec,
            )
        except Exception:
            pass
        # Also update in the app database in case it uses a different Mongo DB.
        try:
            run_updates: dict = {
                "review_status": "approved",
                "review_action": action.action,
            }
            if manual_rec is not None:
                run_updates["recommendation"] = manual_rec
                run_updates["agents"] = []
                run_updates["agent_count"] = 0
                run_updates["report"] = {}
            database["scenario_runs"].update_one(
                {"run_id": run_id},
                {"$set": run_updates},
            )
        except Exception:
            pass

    return ReviewActionResponse(
        id=str(updated["_id"]),
        status="approved",
        recommendation=updated["final_recommendation"],
    )
