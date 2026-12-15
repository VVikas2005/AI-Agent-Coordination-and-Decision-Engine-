"""Administrator endpoints for reviewing scenario recommendations."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import PyMongoError

from backend.api.schemas.scenarios import (
    AdminReviewItem,
    ReviewActionRequest,
    ReviewActionResponse,
)
from backend.auth import require_admin
from backend.database import get_database
from backend.scenario_cache import store_shared_answer

router = APIRouter(prefix="/api/admin", tags=["administration"])
logger = logging.getLogger(__name__)


@router.get("/reviews", response_model=list[AdminReviewItem])
def list_pending_reviews(
    database: Database[dict[str, Any]] = Depends(get_database),
    _admin: dict[str, str] = Depends(require_admin),
) -> list[AdminReviewItem]:
    reviews = database["scenario_reviews"].find(
        {"status": "pending_review"}
    ).sort("created_at", 1)
    return [
        AdminReviewItem(
            id=str(review["_id"]),
            username=review["username"],
            scenario=review["scenario"],
            model=review["model"],
            draft_recommendation=review["draft_recommendation"],
            agents=review["agents"],
            approval_reason=review.get("approval_reason") or "Administrator review required.",
            created_at=review["created_at"],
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
    database: Database[dict[str, Any]] = Depends(get_database),
    _admin: dict[str, str] = Depends(require_admin),
) -> ReviewActionResponse:
    if not ObjectId.is_valid(review_id):
        raise HTTPException(status_code=404, detail="Review not found.")

    reviews = database["scenario_reviews"]
    current = reviews.find_one({"_id": ObjectId(review_id)})
    if current is None:
        raise HTTPException(status_code=404, detail="Review not found.")
    if current.get("status") != "pending_review":
        raise HTTPException(status_code=409, detail="Review has already been published.")

    recommendation = (
        current["draft_recommendation"]
        if action.action == "approve_ai"
        else action.recommendation
    )
    updated = reviews.find_one_and_update(
        {"_id": current["_id"], "status": "pending_review"},
        {
            "$set": {
                "status": "approved",
                "review_action": "manual" if action.action == "manual" else "approve_ai",
                "final_recommendation": recommendation,
                "published_at": datetime.now(timezone.utc),
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        raise HTTPException(status_code=409, detail="Review has already been published.")

    if (
        action.action == "approve_ai"
        and updated.get("cache_candidate")
        and updated.get("scenario_key")
    ):
        try:
            store_shared_answer(
                database,
                cache_key=updated["scenario_key"],
                model=updated["model"],
                recommendation=updated["draft_recommendation"],
                agents=updated["agents"],
            )
        except PyMongoError as error:
            logger.warning(
                "Shared scenario cache write failed (%s)",
                type(error).__name__,
            )

    return ReviewActionResponse(
        id=str(updated["_id"]),
        status="approved",
        recommendation=updated["final_recommendation"],
    )
