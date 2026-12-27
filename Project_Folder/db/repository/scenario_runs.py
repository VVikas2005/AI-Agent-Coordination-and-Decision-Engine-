"""Scenario-run repository (MongoDB ``scenario_runs`` collection).

Each completed analysis is stored as one document:

``run_id, scenario, model, recommendation, agents, agent_count, duration_ms,
status, created_at``

``agents`` is the ordered list of the five agent outputs.
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError, PyMongoError

from db.mongo import StorageError, get_collection

COLLECTION = "scenario_runs"
# One document per analysis execution: live status, event history and outputs.
EXECUTIONS = "workflow_executions"
# A running execution whose owner stops refreshing it for this long is dead.
STALE_AFTER = timedelta(seconds=30)
INTERRUPTED_MESSAGE = "The server stopped before this step finished."
NO_ID = {"_id": 0}
SUMMARY_PROJECTION = {"_id": 0, "agents": 0, "workflow": 0}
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



def ensure_indexes() -> None:
    """Create the collection indexes if they do not exist (idempotent)."""
    try:
        collection = get_collection(COLLECTION)
        collection.create_index([("run_id", ASCENDING)], unique=True)
        collection.create_index([("created_at", DESCENDING)])
        collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
        executions = get_collection(EXECUTIONS)
        executions.create_index([("user_id", ASCENDING), ("started_at", DESCENDING)])
        executions.create_index([("user_id", ASCENDING), ("run_id", ASCENDING)])
        executions.create_index([("status", ASCENDING), ("heartbeat_at", ASCENDING)])
    except PyMongoError as error:
        raise StorageError(
            f"Could not initialise the '{COLLECTION}' collection: {error}"
        ) from error


def new_run_id() -> str:
    return f"RUN-{uuid4().hex[:12].upper()}"


# Backward-compatible alias for older callers/tests.
_new_run_id = new_run_id


# ---- Review lifecycle -------------------------------------------------------
# "approved" is an administrator sign-off that is still held back; "published"
# is visible to the owner. Records saved before the two were separated store
# "approved" without the hold flag and were already visible.
REVIEW_STATUSES = ("pending_review", "needs_clarification", "approved", "rejected", "published")


def effective_status(stored: Optional[str], awaiting_publication: Any = False) -> str:
    """The lifecycle status of a stored review or run. Unknown values are hidden."""
    if stored == "approved":
        return "approved" if awaiting_publication else "published"
    if not stored:
        return "published"
    return stored if stored in REVIEW_STATUSES else "pending_review"


def review_status_of(review: dict[str, Any]) -> str:
    return effective_status(review.get("status"), review.get("awaiting_publication"))


def status_filter(status: str) -> dict[str, Any]:
    """MongoDB filter on ``scenario_reviews`` matching one lifecycle status."""
    if status == "approved":
        return {"status": "approved", "awaiting_publication": True}
    if status == "published":
        return {"$or": [{"status": "published"},
                        {"status": "approved", "awaiting_publication": {"$ne": True}}]}
    return {"status": status}


_RELEASED_RUNS = {
    "$or": [
        {"review_status": "published"},
        {"review_status": "approved", "awaiting_publication": {"$ne": True}},
        {"review_status": {"$exists": False}},
    ]
}


def version_snapshot(review: dict[str, Any], *, version: int, action: str, status: str,
                     recommendation: str, actor_username: str, at: Any,
                     source: str = "ai", reason: str = "") -> dict[str, Any]:
    """What the decision and its evidence looked like after one change."""
    return {
        "version": version,
        "created_at": at,
        "actor_username": actor_username,
        "action": action,
        "status": status,
        "source": source,
        "reason": reason,
        "recommendation": recommendation,
        "evidence": review.get("evidence") or {},
        "decision_outcome": review.get("decision_outcome", "final"),
        "confidence": review.get("confidence", "medium"),
    }


def review_versions(review: dict[str, Any]) -> list[dict[str, Any]]:
    """Stored versions; older records get them rebuilt from their own stored fields."""
    if review.get("versions"):
        return list(review["versions"])
    status = review_status_of(review)
    reviewed = bool(review.get("review_action"))
    draft = review.get("draft_recommendation") or ""
    first = version_snapshot(
        review, version=1, action="submitted",
        status="pending_review" if reviewed or review.get("approval_reason") else status,
        recommendation=draft, actor_username=review.get("username") or "",
        at=review.get("created_at"))
    versions = [{**first, "reconstructed": True}]
    if reviewed:
        action = review["review_action"]
        second = version_snapshot(
            review, version=2, action=action, status=status,
            recommendation=review.get("final_recommendation") or draft,
            actor_username=review.get("reviewed_by_username") or "",
            at=review.get("reviewed_at"),
            source={"manual": "manual", "edit_approve": "edited"}.get(action, "ai"))
        versions.append({**second, "reconstructed": True})
    return versions


REVIEW_LOCK_TTL = timedelta(seconds=30)


class ReviewBusy(RuntimeError):
    """Another request is changing this review right now."""


@contextmanager
def review_lock(collection: Any, review_oid: Any):
    """One writer per review, across server processes."""
    now = datetime.now(timezone.utc)
    token = uuid4().hex
    claimed = collection.update_one(
        {"_id": review_oid,
         "$or": [{"lock_until": None}, {"lock_until": {"$lt": now}}]},
        {"$set": {"lock_token": token, "lock_until": now + REVIEW_LOCK_TTL}},
    )
    if not claimed.matched_count:
        raise ReviewBusy("This review is being updated by someone else. Try again.")
    try:
        yield
    finally:
        try:
            collection.update_one({"_id": review_oid, "lock_token": token},
                                  {"$unset": {"lock_token": "", "lock_until": ""}})
        except PyMongoError:
            pass  # the lock expires by itself


def _workflow_summary(workflow: dict[str, Any]) -> dict[str, int]:
    """Counts from a run's recorded trace; empty for runs without one."""
    if not workflow:
        return {}
    steps = [*(workflow.get("agents") or []), *(workflow.get("tasks") or [])]
    tasks = sorted(workflow.get("tasks") or [], key=lambda t: t.get("started_at") or "")
    # Parallel means the recorded time ranges really overlapped.
    overlapped = any(
        later.get("started_at", "") < earlier.get("finished_at", "")
        for earlier, later in zip(tasks, tasks[1:])
    )
    return {
        "follow_ups": len(tasks),
        "parallel_groups": int(overlapped),
        "retries": sum(len(s.get("retries") or []) for s in steps),
        "failures": sum(1 for s in steps if s.get("status") == "error"),
        "human_review": int(bool((workflow.get("conditions") or {}).get("human_review", {}).get("met"))),
    }


def save_scenario_run(
    analysis: Any,
    *,
    duration_ms: Optional[int] = None,
    memory_used: Optional[list[str]] = None,
    memory_matches: Optional[list[dict[str, Any]]] = None,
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
        "scenario": payload["scenario"],
        "model": payload["model"],
        "recommendation": payload["recommendation"],
        "agents": agents,
        "agent_count": len(agents),
        "evidence": dict(evidence) if isinstance(evidence, dict) else {},
        "report": dict(report) if isinstance(report, dict) else {},
        "validation": list(validation) if isinstance(validation, list) else [],
        "agent_statuses": list(agent_statuses) if isinstance(agent_statuses, list) else [],
        "workflow": payload.get("workflow") or {},
        "workflow_summary": _workflow_summary(payload.get("workflow") or {}),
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
        "review_status": review_status,
        "approval_reason": resolved_approval_reason,
        "requires_approval": resolved_requires_approval,
        "created_at": datetime.now(timezone.utc),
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
    "approved": "Approved and waiting to be published.",
    "needs_clarification": "Administrator requested clarification before publishing.",
    "rejected": "This recommendation was rejected by an administrator.",
}


def _hide_unpublished_ai_fields(doc: dict[str, Any], status_label: str) -> None:
    """Remove AI-derived material that has not been approved for the user."""
    doc["evidence"] = {}
    doc["confidence_assessment"] = {}
    doc["validation"] = []
    doc["agent_statuses"] = []
    doc["workflow"] = {}
    doc["workflow_summary"] = {}
    doc["decision_outcome"] = status_label
    doc["confidence"] = status_label


def _sanitize_run_for_user(document: dict[str, Any]) -> dict[str, Any]:
    """Ensure unapproved or manually-overridden runs never expose unapproved AI drafts."""
    doc = dict(document)
    review_status = effective_status(doc.get("review_status"), doc.get("awaiting_publication"))
    is_unapproved = review_status != "published"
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
                {"$and": [{"recommendation": {"$regex": pattern, "$options": "i"}}, _RELEASED_RUNS]},
            ]
        }
        filters = {"$and": [filters, text_filter]} if filters else text_filter
    try:
        cursor = (
            get_collection(COLLECTION)
            .find(filters, SUMMARY_PROJECTION)
            .sort("created_at", DESCENDING)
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
    """Find past published runs with keyword overlap against ``scenario``.

    Published-only memory: held, pending and rejected runs are never reused. Each result includes a
    human-readable ``why`` explanation and the overlapping keywords.
    """
    filters: dict[str, Any] = {}
    if user_id is not None:
        filters["user_id"] = str(user_id)
    # Legacy runs without review_status are allowed so older history still works.
    filters.update(_RELEASED_RUNS)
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
            scored.append((len(overlap), match))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [document for _, document in scored[: max(limit, 0)]]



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
    review_status: str = "published",
    review_note: Optional[str] = None,
    reviewed_by_username: Optional[str] = None,
    reviewed_at: Optional[datetime] = None,
    content: Optional[dict[str, Any]] = None,
) -> bool:
    """Apply an administrator review decision to the stored scenario run.

    ``content`` restores AI output (agents, report, evidence) from the review.
    """
    # Keep the two status representations in lockstep. Previously an approved
    # run kept status="completed" and requires_approval=True, producing
    # conflicting human-review statuses in the UI.
    released = review_status == "published"
    updates: dict[str, Any] = {
        "review_status": review_status,
        "status": review_status,
        "review_action": review_action,
        "requires_approval": not released,
        "awaiting_publication": review_status == "approved",
        **(content or {}),
    }
    if released:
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
    elif recommendation is not None:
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


class ExecutionBusy(RuntimeError):
    """Another process is still running this request id."""


def _execution_id(user_id: str, request_id: str) -> str:
    return f"{user_id}:{request_id}"


def claim_execution(user_id: str, request_id: str) -> tuple[int, dict[str, Any]]:
    """Atomically take ownership of a request id.

    Returns the new attempt number and the previous attempt's document (empty
    for a first attempt), so its history can be kept.
    """
    key = _execution_id(user_id, request_id)
    now = datetime.now(timezone.utc)
    owner = {"status": "running", "heartbeat_at": now}
    try:
        collection = get_collection(EXECUTIONS)
        previous = collection.find_one({"_id": key})
        if previous is None:
            collection.insert_one({
                "_id": key, "user_id": user_id, "request_id": request_id, "attempt": 1,
                "started_at": now, "agents": {}, "conditions": {}, "events": [], **owner,
            })
            return 1, {}
        heartbeat = previous.get("heartbeat_at")
        if previous.get("status") == "running" and heartbeat:
            if now - heartbeat.replace(tzinfo=timezone.utc) < STALE_AFTER:
                raise ExecutionBusy(request_id)
            _expire_stale({"_id": key})
            previous = collection.find_one({"_id": key})
        attempt = previous.get("attempt", 1) + 1
        taken = collection.update_one(
            {"_id": key, "attempt": previous.get("attempt", 1)},
            {"$set": {"attempt": attempt, **owner}},
        )
        if not taken.matched_count:
            raise ExecutionBusy(request_id)
        return attempt, previous
    except DuplicateKeyError as error:
        raise ExecutionBusy(request_id) from error
    except PyMongoError as error:
        raise StorageError(f"Could not record the execution: {error}") from error


def save_execution_state(user_id: str, request_id: str, attempt: int, state: dict[str, Any]) -> None:
    """Write the whole current state, so a missed write is repaired by the next."""
    try:
        get_collection(EXECUTIONS).update_one(
            {"_id": _execution_id(user_id, request_id), "attempt": attempt},
            {"$set": {**state, "user_id": user_id, "request_id": request_id,
                      "heartbeat_at": datetime.now(timezone.utc)}},
            upsert=True,
        )
    except DuplicateKeyError:
        pass  # a newer attempt owns this request id
    except PyMongoError as error:
        raise StorageError(f"Could not save execution progress: {error}") from error


def _expire_stale(filters: dict[str, Any]) -> None:
    """Mark executions whose owning process stopped as interrupted."""
    collection = get_collection(EXECUTIONS)
    cutoff = datetime.now(timezone.utc) - STALE_AFTER
    for doc in list(collection.find({**filters, "status": "running", "heartbeat_at": {"$lt": cutoff}})):
        at = doc["heartbeat_at"].replace(tzinfo=timezone.utc).isoformat()
        agents = doc.get("agents") or {}
        events = list(doc.get("events") or [])
        for node_id, entry in agents.items():
            if entry.get("status") == "running":
                entry.update(status="error", finished_at=at, error=INTERRUPTED_MESSAGE)
                events.append({"type": "failed", "node": node_id, "at": at,
                               "detail": INTERRUPTED_MESSAGE, "from": []})
        events.append({"type": "run_interrupted", "node": "", "at": at,
                       "detail": "No further progress was recorded.", "from": []})
        collection.update_one(
            {"_id": doc["_id"], "status": "running", "heartbeat_at": doc["heartbeat_at"]},
            {"$set": {"status": "interrupted", "agents": agents, "events": events,
                      "finished_at": at}},
        )


def _execution_match(user_id: str, ref: str) -> dict[str, Any]:
    return {"user_id": user_id, "$or": [{"request_id": ref}, {"run_id": ref}]}


def find_execution(user_id: str, ref: str) -> Optional[dict[str, Any]]:
    """One execution by request id or run id, owned by ``user_id``."""
    try:
        _expire_stale(_execution_match(user_id, ref))
        return get_collection(EXECUTIONS).find_one(_execution_match(user_id, ref), NO_ID)
    except PyMongoError as error:
        raise StorageError(f"Could not load execution progress: {error}") from error


def list_executions(user_id: str, limit: int = 20, skip: int = 0) -> list[dict[str, Any]]:
    """Recent executions, including ones that failed and never produced a run."""
    fields = ("request_id", "run_id", "status", "attempt", "scenario", "started_at", "finished_at")
    try:
        _expire_stale({"user_id": user_id})
        rows = (get_collection(EXECUTIONS)
                .find({"user_id": user_id}, {"_id": 0, **{name: 1 for name in fields}})
                .sort("started_at", DESCENDING).skip(max(skip, 0)).limit(max(min(limit, 100), 1)))
        return [
            {key: value.replace(tzinfo=timezone.utc).isoformat() if isinstance(value, datetime) else value
             for key, value in row.items()}
            for row in rows
        ]
    except PyMongoError as error:
        raise StorageError(f"Could not list executions: {error}") from error


def append_execution_event(user_id: str, run_id: str, event: dict[str, Any]) -> None:
    """Add a later event (such as publication) to a finished execution."""
    try:
        get_collection(EXECUTIONS).update_one(
            {"user_id": user_id, "run_id": run_id, "status": {"$ne": "running"}},
            {"$push": {"events": event}},
        )
    except PyMongoError as error:
        raise StorageError(f"Could not record the execution event: {error}") from error
