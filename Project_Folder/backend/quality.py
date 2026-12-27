"""Shared helpers for the quality dashboard.

Quality rates are based on stored human signals: user feedback and admin review
decisions. These are quality indicators, not automatic proof that an answer is
objectively correct.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any, Optional

from db.repository.scenario_runs import review_status_of


def _rate(part: int, total: int) -> Optional[float]:
    return round((part / total) * 100, 1) if total else None


def _utc_naive(value: Any) -> Optional[datetime]:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def summarize_reviews(reviews: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Summarize admin review decisions from scenario_reviews documents."""
    items = list(reviews)
    total = len(items)
    pending = sum(1 for review in items if review.get("status") == "pending_review")
    review_required = sum(
        1
        for review in items
        if review.get("approval_reason")
        or review.get("review_action")
        or review.get("status") == "pending_review"
    )
    direct_approved = sum(
        1
        for review in items
        if review_status_of(review) == "published"
        and not review.get("approval_reason")
        and not review.get("review_action")
    )
    published = [
        review
        for review in items
        if review_status_of(review) == "published"
        and (review.get("approval_reason") or review.get("review_action"))
    ]
    ai_approved = sum(
        1 for review in published if review.get("review_action") == "approve_ai"
    )
    edited_approved = sum(
        1 for review in published if review.get("review_action") == "edit_approve"
    )
    manual_published = sum(
        1 for review in published if review.get("review_action") == "manual"
    )
    decided = ai_approved + edited_approved + manual_published

    by_status = {
        name: sum(1 for review in items if review.get("status") and review_status_of(review) == name)
        for name in ("approved", "rejected", "needs_clarification")
    }

    turnarounds_ms: list[int] = []
    for review in items:
        created = _utc_naive(review.get("created_at"))
        reviewed = _utc_naive(review.get("reviewed_at"))
        if created and reviewed and reviewed >= created:
            turnarounds_ms.append(round((reviewed - created).total_seconds() * 1000))

    return {
        "total": total,
        "review_required": review_required,
        "review_required_rate": _rate(review_required, total),
        "pending": pending,
        "awaiting_publication": by_status["approved"],
        "rejected": by_status["rejected"],
        "needs_clarification": by_status["needs_clarification"],
        "direct_approved": direct_approved,
        "published": len(published),
        "ai_approved": ai_approved,
        "edited_approved": edited_approved,
        "manual_published": manual_published,
        "ai_approval_rate": _rate(ai_approved, decided),
        "manual_override_rate": _rate(manual_published + edited_approved, decided),
        "average_review_time_ms": (
            round(sum(turnarounds_ms) / len(turnarounds_ms))
            if turnarounds_ms
            else None
        ),
    }


def combine_quality(
    run_stats: dict[str, Any],
    reviews: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """Combine run feedback stats with admin review stats."""
    return {**run_stats, "reviews": summarize_reviews(reviews)}
