"""Scenario-run repository (MongoDB ``scenario_runs`` collection).

Each completed analysis is stored as one document:

``run_id, scenario, model, recommendation, agents, agent_count, duration_ms,
status, created_at``

``agents`` is the ordered list of the five agent outputs.
"""
from __future__ import annotations

import re
import hashlib
import unicodedata
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import PyMongoError

from db.mongo import StorageError, get_collection

COLLECTION = "scenario_runs"
NO_ID = {"_id": 0}
SUMMARY_PROJECTION = {"_id": 0, "agents": 0}
MEMORY_PROJECTION = {
    "_id": 0,
    "run_id": 1,
    "scenario": 1,
    "recommendation": 1,
    "created_at": 1,
}

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "have", "has",
        "are", "was", "were", "will", "would", "can", "could", "should", "may",
        "might", "must", "not", "but", "our", "you", "your", "they", "their",
        "its", "is", "be", "been", "being", "do", "does", "did", "of", "to",
        "in", "on", "at", "by", "or", "as", "if", "then", "than", "so", "such",
        "about", "into", "over", "under", "after", "before", "between",
        "during", "within", "without", "more", "most", "less", "least", "very",
        "also", "only", "just", "any", "all", "some", "each", "other",
        "another", "same", "new", "current", "key", "main", "decide",
        "decision", "scenario", "business", "company", "need", "needs",
        "required", "require", "requirements", "next", "month", "months",
        "week", "weeks", "day", "days", "year", "years", "percent", "lakh",
        "crore", "million", "use", "using", "get", "got", "make", "made",
    }
)


def _keywords(text: str) -> set[str]:
    """Lower-case words used for simple keyword overlap matching."""
    return {
        word
        for word in re.findall(r"[a-z0-9]{3,}", (text or "").lower())
        if word not in _STOPWORDS
    }


def normalize_scenario_for_cache(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "").casefold()
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def scenario_cache_key(text: str) -> str:
    normalized = normalize_scenario_for_cache(text)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()



def ensure_indexes() -> None:
    """Create the collection indexes if they do not exist (idempotent)."""
    try:
        collection = get_collection(COLLECTION)
        collection.create_index([("run_id", ASCENDING)], unique=True)
        collection.create_index([("created_at", DESCENDING)])
        collection.create_index(
            [("user_id", ASCENDING), ("created_at", DESCENDING), ("_id", DESCENDING)]
        )
        collection.create_index(
            "scenario_id",
            unique=True,
            partialFilterExpression={"scenario_id": {"$type": "string", "$gt": ""}},
            name="unique_scenario_id",
        )
        collection.create_index(
            [("user_id", ASCENDING), ("scenario_cache_key", ASCENDING)],
        )
    except PyMongoError as error:
        raise StorageError(
            f"Could not initialise the '{COLLECTION}' collection: {error}"
        ) from error


def new_run_id() -> str:
    return f"RUN-{uuid4().hex[:12].upper()}"


# Backward-compatible alias for older callers/tests.
_new_run_id = new_run_id


def save_scenario_run(
    analysis: Any,
    *,
    duration_ms: Optional[int] = None,
    memory_used: Optional[list[str]] = None,
    memory_matches: Optional[list[dict[str, Any]]] = None,
    original_scenario: Optional[str] = None,
    enhanced_scenario: Optional[str] = None,
    user_id: Optional[str] = None,
    username: Optional[str] = None,
    review_status: str = "approved",
    approval_reason: Optional[str] = None,
    requires_approval: Optional[bool] = None,
    review_id: Optional[str] = None,
    run_id: Optional[str] = None,
) -> dict[str, Any]:
    """Persist one completed analysis and return the stored document.

    ``analysis`` may be a Pydantic model or a plain mapping with the fields
    ``scenario``, ``model``, ``recommendation`` and ``agents``.
    """
    payload = (
        analysis.model_dump()
        if hasattr(analysis, "model_dump")
        else dict(analysis)
    )
    agents = [dict(agent) for agent in payload.get("agents", [])]
    evidence = payload.get("evidence") or {}
    if hasattr(evidence, "model_dump"):
        evidence = evidence.model_dump()
    report = payload.get("report") or {}
    validation = payload.get("validation") or []
    agent_statuses = payload.get("agent_statuses") or []
    confidence_assessment = payload.get("confidence_assessment") or {}
    if hasattr(confidence_assessment, "model_dump"):
        confidence_assessment = confidence_assessment.model_dump()
    resolved_approval_reason = (
        approval_reason
        if approval_reason is not None
        else payload.get("approval_reason")
    )
    resolved_requires_approval = (
        requires_approval
        if requires_approval is not None
        else bool(payload.get("requires_approval", review_status == "pending_review"))
    )
    document: dict[str, Any] = {
        "run_id": run_id or new_run_id(),
        "original_scenario": original_scenario if original_scenario is not None else payload["scenario"],
        "enhanced_scenario": enhanced_scenario if enhanced_scenario is not None else payload["scenario"],
        "scenario": payload["scenario"],
        "scenario_normalized": normalize_scenario_for_cache(payload["scenario"]),
        "scenario_cache_key": scenario_cache_key(payload["scenario"]),
        "model": payload["model"],
        "model_usage": dict(payload.get("model_usage") or {}),
        "recommendation": payload["recommendation"],
        "agents": agents,
        "agent_count": len(agents),
        "evidence": dict(evidence) if isinstance(evidence, dict) else {},
        "report": dict(report) if isinstance(report, dict) else {},
        "validation": list(validation) if isinstance(validation, list) else [],
        "agent_statuses": list(agent_statuses) if isinstance(agent_statuses, list) else [],
        "decision_outcome": payload.get("decision_outcome", "final"),
        "confidence": payload.get("confidence", "medium"),
        "scenario_id": payload.get("scenario_id", ""),
        "execution_id": payload.get("execution_id", ""),
        "confidence_assessment": (
            dict(confidence_assessment)
            if isinstance(confidence_assessment, dict)
            else {}
        ),
        "memory_used": list(memory_used or []),
        "memory_matches": list(memory_matches or []),
        "status": "completed",
        "processing_status": "completed",
        "review_status": review_status,
        "approval_reason": resolved_approval_reason,
        "requires_approval": resolved_requires_approval,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
        "final_recommendation": payload["recommendation"],
        "executive_summary": dict(report).get("executive_summary", ""),
        "risk_assessments": (
            dict(report).get("risk_assessment")
            or dict(report).get("risk_assessments")
            or []
        ),
        "confidence_assessment": (
            dict(confidence_assessment)
            if isinstance(confidence_assessment, dict)
            else {}
        ),
        "supporting_reasoning": dict(report).get("decision_justification", ""),
        "recommended_actions": (
            dict(report).get("implementation_roadmap")
            or dict(report).get("recommended_actions")
            or []
        ),
        "scenario_understanding": dict(payload.get("scenario_understanding") or {}),
    }
    if review_id is not None:
        document["review_id"] = str(review_id)
    if user_id is not None:
        document["user_id"] = str(user_id)
    if username:
        document["username"] = username
    if duration_ms is not None:
        document["duration_ms"] = int(duration_ms)

    try:
        get_collection(COLLECTION).insert_one(dict(document))
    except PyMongoError as error:
        raise StorageError(f"Could not save the scenario run: {error}") from error

    return document


_UNAPPROVED_MESSAGES = {
    "pending_review": "Waiting for administrator review.",
    "needs_clarification": "Administrator requested clarification before publishing.",
    "rejected": "This recommendation was rejected by an administrator.",
}


def _hide_unpublished_ai_fields(doc: dict[str, Any], status_label: str) -> None:
    """Remove AI-derived material that has not been approved for the user."""
    doc["evidence"] = {}
    doc["confidence_assessment"] = {}
    doc["validation"] = []
    doc["agent_statuses"] = []
    doc["model_usage"] = {}
    doc["decision_outcome"] = status_label
    doc["confidence"] = status_label


def _sanitize_run_for_user(document: dict[str, Any]) -> dict[str, Any]:
    """Ensure unapproved or manually-overridden runs never expose unapproved AI drafts."""
    doc = dict(document)
    review_status = doc.get("review_status") or "approved"
    if review_status not in {"pending_review", "approved", "needs_clarification", "rejected"}:
        review_status = "approved"
    is_unapproved = review_status != "approved"
    doc["status"] = review_status
    if doc.get("review_id") and not doc.get("id"):
        doc["id"] = str(doc["review_id"])
    # An approved run is never "awaiting approval", even if an older document
    # still carries the pre-approval flag/ reason.
    doc["requires_approval"] = is_unapproved or (
        doc.get("review_action") == "manual" and bool(doc.get("approval_reason"))
    )
    if is_unapproved:
        doc["recommendation"] = _UNAPPROVED_MESSAGES.get(
            review_status, "Waiting for administrator review."
        )
        doc["agents"] = []
        doc["report"] = {}
        _hide_unpublished_ai_fields(doc, review_status)
    elif doc.get("review_action") == "manual":
        doc["agents"] = []
        doc["report"] = {}
        _hide_unpublished_ai_fields(doc, "manual")
    return doc


def list_scenario_runs(
    limit: int = 20,
    skip: int = 0,
    query: Optional[str] = None,
    user_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Return recent run summaries, newest first (agent outputs omitted).

    ``query`` filters scenarios and recommendations by case-insensitive text.
    """
    filters: dict[str, Any] = {}
    if user_id is not None:
        filters["user_id"] = str(user_id)
    if query and query.strip():
        pattern = re.escape(query.strip())
        text_filter = {
            "$or": [
                {"scenario": {"$regex": pattern, "$options": "i"}},
                {"recommendation": {"$regex": pattern, "$options": "i"}},
            ]
        }
        filters = {"$and": [filters, text_filter]} if filters else text_filter
    try:
        cursor = (
            get_collection(COLLECTION)
            .find(filters, SUMMARY_PROJECTION)
            .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
            .skip(max(skip, 0))
            .limit(max(min(limit, 100), 1))
        )
        return [_sanitize_run_for_user(doc) for doc in cursor]
    except PyMongoError as error:
        raise StorageError(f"Could not list scenario runs: {error}") from error


def _memory_reason(overlap: set[str]) -> str:
    words = sorted(overlap)
    if not words:
        return "Similar past decision."
    shown = ", ".join(words[:4])
    extra = len(words) - 4
    if extra > 0:
        shown += f" +{extra} more"
    return f"Similar because both mention: {shown}."


def find_relevant_runs(
    scenario: str,
    limit: int = 3,
    candidates: int = 100,
    min_score: int = 2,
    user_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Find past approved runs with keyword overlap against ``scenario``.

    Approved-only memory: only runs marked review_status='approved' (or legacy
    runs with no review_status field) are eligible. Each result includes a
    human-readable ``why`` explanation and the overlapping keywords.
    """
    filters: dict[str, Any] = {}
    if user_id is not None:
        filters["user_id"] = str(user_id)
    # Approved-only memory. Legacy runs without review_status are allowed so
    # older saved history still works.
    filters["$or"] = [
        {"review_status": "approved"},
        {"review_status": {"$exists": False}},
    ]
    try:
        cursor = (
            get_collection(COLLECTION)
            .find(filters, {**MEMORY_PROJECTION, "review_status": 1})
            .sort("created_at", DESCENDING)
            .limit(max(candidates, 1))
        )
        documents = list(cursor)
    except PyMongoError as error:
        raise StorageError(f"Could not search past runs: {error}") from error

    current_words = _keywords(scenario)
    scored: list[tuple[int, dict[str, Any]]] = []
    for document in documents:
        overlap = current_words & _keywords(document.get("scenario", ""))
        if len(overlap) >= min_score:
            match = dict(document)
            match["overlap"] = sorted(overlap)[:8]
            match["why"] = _memory_reason(overlap)
            match["historical_reference"] = True
            match["not_current_fact"] = True
            scored.append((len(overlap), match))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [document for _, document in scored[: max(limit, 0)]]


def find_exact_scenario_run(
    scenario: str,
    user_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    cache_key = scenario_cache_key(scenario)
    normalized = normalize_scenario_for_cache(scenario)
    filters: dict[str, Any] = {
        "status": "completed",
        "$and": [
            {
                "$or": [
                    {"review_status": "approved"},
                    {"review_status": {"$exists": False}},
                ]
            },
            {
                "$or": [
                    {"scenario_cache_key": cache_key},
                    {"scenario_normalized": normalized},
                    {"scenario": scenario.strip()},
                ]
            },
        ],
    }
    if user_id is not None:
        filters["user_id"] = str(user_id)
    try:
        doc = get_collection(COLLECTION).find_one(
            filters,
            NO_ID,
            sort=[("created_at", DESCENDING), ("_id", DESCENDING)],
        )
        return _sanitize_run_for_user(doc) if doc is not None else None
    except PyMongoError as error:
        raise StorageError(f"Could not search exact scenario cache: {error}") from error



def get_scenario_run(
    run_id: str,
    user_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Return one stored run including every agent output, or ``None``."""
    filters: dict[str, Any] = {"run_id": run_id}
    if user_id is not None:
        filters["user_id"] = str(user_id)
    try:
        doc = get_collection(COLLECTION).find_one(filters, NO_ID)
        return _sanitize_run_for_user(doc) if doc is not None else None
    except PyMongoError as error:
        raise StorageError(f"Could not load scenario run: {error}") from error


def count_scenario_runs(user_id: Optional[str] = None) -> int:
    """Total number of stored scenario runs."""
    filters: dict[str, Any] = {}
    if user_id is not None:
        filters["user_id"] = str(user_id)
    try:
        return get_collection(COLLECTION).count_documents(filters)
    except PyMongoError as error:
        raise StorageError(f"Could not count scenario runs: {error}") from error


def set_run_review_status(run_id: str, review_status: str) -> bool:
    """Update a run's review status (approved/pending_review)."""
    try:
        result = get_collection(COLLECTION).update_one(
            {"run_id": run_id},
            {"$set": {"review_status": review_status}},
        )
        return result.matched_count > 0
    except PyMongoError as error:
        raise StorageError(f"Could not update run review status: {error}") from error


def publish_run_review(
    run_id: str,
    *,
    review_action: str,
    recommendation: Optional[str] = None,
    review_status: str = "approved",
    review_note: Optional[str] = None,
    reviewed_by_username: Optional[str] = None,
    reviewed_at: Optional[datetime] = None,
) -> bool:
    """Apply an administrator review decision to the stored scenario run."""
    # Keep the two status representations in lockstep. Previously an approved
    # run kept status="completed" and requires_approval=True, producing
    # conflicting human-review statuses in the UI.
    approved = review_status == "approved"
    updates: dict[str, Any] = {
        "review_status": review_status,
        "status": review_status,
        "review_action": review_action,
        "requires_approval": not approved,
    }
    if approved:
        updates["approval_reason"] = ""
    if review_note is not None:
        updates["review_note"] = review_note
    if reviewed_by_username is not None:
        updates["reviewed_by_username"] = reviewed_by_username
    if reviewed_at is not None:
        updates["reviewed_at"] = reviewed_at
    if review_action == "manual" and recommendation is not None:
        updates["recommendation"] = recommendation
        updates["agents"] = []
        updates["agent_count"] = 0
        updates["report"] = {}
    elif review_action == "edit_approve" and recommendation is not None:
        updates["recommendation"] = recommendation
    try:
        result = get_collection(COLLECTION).update_one(
            {"run_id": run_id},
            {"$set": updates},
        )
        return result.matched_count > 0
    except PyMongoError as error:
        raise StorageError(f"Could not publish run review: {error}") from error


def set_run_feedback(
    run_id: str,
    *,
    user_id: str,
    helpful: Optional[bool],
    note: str = "",
    outcome: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Store user feedback for a run owned by ``user_id``."""
    feedback = {
        "helpful": helpful,
        "note": note.strip(),
        "outcome": outcome,
        "updated_at": datetime.now(timezone.utc),
    }
    try:
        result = get_collection(COLLECTION).update_one(
            {"run_id": run_id, "user_id": str(user_id)},
            {"$set": {"feedback": feedback}},
        )
    except PyMongoError as error:
        raise StorageError(f"Could not save feedback: {error}") from error
    if result.matched_count == 0:
        return None
    return get_scenario_run(run_id, user_id=user_id)


def _percent(part: int, total: int) -> Optional[float]:
    return round((part / total) * 100, 1) if total else None


def get_quality_stats(user_id: Optional[str] = None) -> dict[str, Any]:
    """Aggregate user feedback and timing data from stored runs.

    Admin review decisions live in a separate collection, so the API route
    combines these run stats with review stats.
    """
    filters: dict[str, Any] = {}
    if user_id is not None:
        filters["user_id"] = str(user_id)
    projection = {
        "_id": 0,
        "run_id": 1,
        "duration_ms": 1,
        "memory_used": 1,
        "feedback": 1,
    }
    try:
        documents = list(get_collection(COLLECTION).find(filters, projection))
    except PyMongoError as error:
        raise StorageError(f"Could not build quality stats: {error}") from error

    total_runs = len(documents)
    helpful = 0
    not_helpful = 0
    feedback_given = 0
    worked = 0
    partial = 0
    did_not_work = 0
    outcome_given = 0
    durations: list[int] = []
    memory_runs = 0
    recent_feedback: list[dict[str, Any]] = []

    for document in documents:
        feedback = document.get("feedback") or {}
        if not isinstance(feedback, dict):
            feedback = {}
        is_helpful = feedback.get("helpful")
        outcome = feedback.get("outcome")
        note = str(feedback.get("note") or "").strip()
        if is_helpful is not None or outcome or note:
            feedback_given += 1
        if is_helpful is True:
            helpful += 1
        elif is_helpful is False:
            not_helpful += 1
        if outcome == "worked":
            worked += 1
        elif outcome == "partial":
            partial += 1
        elif outcome == "did_not_work":
            did_not_work += 1
        if outcome:
            outcome_given += 1
        if note or is_helpful is not None or outcome:
            updated_at = feedback.get("updated_at")
            if isinstance(updated_at, datetime) and updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=timezone.utc)
            recent_feedback.append(
                {
                    "run_id": document.get("run_id", ""),
                    "helpful": is_helpful if isinstance(is_helpful, bool) else None,
                    "outcome": outcome,
                    "note": note,
                    "updated_at": updated_at,
                }
            )
        duration = document.get("duration_ms")
        if isinstance(duration, (int, float)) and duration > 0:
            durations.append(int(duration))
        if document.get("memory_used"):
            memory_runs += 1

    def _sort_time(value: Any) -> datetime:
        """Normalize stored timestamps to naive UTC for safe comparisons."""
        if not isinstance(value, datetime):
            return datetime.min
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    recent_feedback.sort(
        key=lambda item: _sort_time(item.get("updated_at")),
        reverse=True,
    )

    return {
        "total_runs": total_runs,
        "average_duration_ms": (
            round(sum(durations) / len(durations)) if durations else None
        ),
        "memory_used_runs": memory_runs,
        "feedback": {
            "with_feedback": feedback_given,
            "without_feedback": total_runs - feedback_given,
            "helpful": helpful,
            "not_helpful": not_helpful,
            "helpful_rate": _percent(helpful, helpful + not_helpful),
            "not_helpful_rate": _percent(not_helpful, helpful + not_helpful),
            "recent": recent_feedback[:5],
        },
        "outcomes": {
            "with_outcome": outcome_given,
            "worked": worked,
            "partial": partial,
            "did_not_work": did_not_work,
            "worked_rate": _percent(worked, outcome_given),
        },
    }
