"""Shared helpers for the quality dashboard.

Quality rates are based on stored human signals: user feedback and admin review
decisions. These are quality indicators, not automatic proof that an answer is
objectively correct.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Optional


def _rate(part: int, total: int) -> Optional[float]:
    return round((part / total) * 100, 1) if total else None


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
        if review.get("status") == "approved"
        and not review.get("approval_reason")
        and not review.get("review_action")
    )
    published = [
        review
        for review in items
        if review.get("status") == "approved"
        and (review.get("approval_reason") or review.get("review_action"))
    ]
    ai_approved = sum(
        1 for review in published if review.get("review_action") == "approve_ai"
    )
    manual_published = sum(
        1 for review in published if review.get("review_action") == "manual"
    )
    decided = ai_approved + manual_published

    return {
        "total": total,
        "review_required": review_required,
        "review_required_rate": _rate(review_required, total),
        "pending": pending,
        "direct_approved": direct_approved,
        "published": len(published),
        "ai_approved": ai_approved,
        "manual_published": manual_published,
        "ai_approval_rate": _rate(ai_approved, decided),
        "manual_override_rate": _rate(manual_published, decided),
    }


def combine_quality(
    run_stats: dict[str, Any],
    reviews: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """Combine run feedback stats with admin review stats."""
    return {**run_stats, "reviews": summarize_reviews(reviews)}
