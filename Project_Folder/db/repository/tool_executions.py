"""Tool execution history (MongoDB ``tool_executions`` collection).

Records the real calls the agent workflow makes. Recording is best effort: a
storage problem is logged and never interrupts an analysis. Nothing is recorded
unless a request has called ``begin()``.
"""
from __future__ import annotations

import functools
import inspect
import json
import logging
import os
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING

from app.monitoring.logging_config import _redact
from db.mongo import get_collection
from db.repository.scenario_runs import review_status_of

COLLECTION = "tool_executions"
MAX_TEXT = 4000
STALE_AFTER = timedelta(minutes=15)  # longer than the maximum model timeout
DEFAULT_RETENTION_DAYS = 30
TTL_INDEX = "retention_ttl"
STATUSES = ("running", "completed", "failed", "retried")

# Pattern-based masking. It cannot recognise names or postal addresses.
# A token starts at a word boundary, or right after an escaped newline or tab in JSON text.
_B = r"(?:\b|(?<=\\[nrt]))"
_PII = [
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[EMAIL]"),
    (re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+"), "[TOKEN]"),
    (re.compile(_B + r"(sk-[\w-]{16,}|AKIA[0-9A-Z]{16}|gh[pousr]_\w{20,}|AIza[\w-]{30,})"), "[API_KEY]"),
    (re.compile(r"(?i)((?:api[_-]?key|token|password|passwd|pwd|secret|authorization)\\?[\"']?"
                r"(?:\s*[=:]\s*|\s+is\s+))\\?[\"']?[^\s\"',;}\\]+"), r"\1[REDACTED]"),
    (re.compile(_B + r"[A-Z]{5}\d{4}[A-Z]\b"), "[PAN]"),
    (re.compile(_B + r"\d{3}-\d{2}-\d{4}\b"), "[SSN]"),
    (re.compile(_B + r"(?:\d{1,3}\.){3}\d{1,3}\b"), "[IP]"),
]
# The lookbehinds also allow a number right after an escaped newline or tab in JSON text.
_DIGITS = re.compile(r"(?:(?<![\w.])|(?<=\\[nrt]))\+?\(?\d(?:[ ()-]{0,2}\d){8,18}(?![\w]|\.\d)")


def _mask_digits(match: re.Match) -> str:
    text = match.group()
    if re.match(r"\d{4}-\d{2}-\d{2}", text):
        return text  # a date, not an identifier
    count = sum(ch.isdigit() for ch in text)
    if count >= 13:
        return "[CARD_OR_ACCOUNT]"
    if count == 12 and not text.startswith("+"):
        return "[ID_NUMBER]"
    return "[PHONE]" if count >= 10 else text


def redact(text: str) -> str:
    for pattern, replacement in _PII:
        text = pattern.sub(replacement, text)
    return _redact(_DIGITS.sub(_mask_digits, text))


def retention_days() -> int:
    """TOOL_HISTORY_RETENTION_DAYS; 0 keeps records forever."""
    try:
        days = int(os.getenv("TOOL_HISTORY_RETENTION_DAYS", str(DEFAULT_RETENTION_DAYS)))
    except ValueError:
        return DEFAULT_RETENTION_DAYS
    return days if days >= 0 else DEFAULT_RETENTION_DAYS
logger = logging.getLogger(__name__)
_group: ContextVar[dict | None] = ContextVar("tool_group", default=None)


def ensure_indexes() -> None:
    try:
        collection = get_collection(COLLECTION)
        collection.create_index([("user_id", ASCENDING), ("started_at", DESCENDING)])
        collection.create_index([("started_at", DESCENDING), ("status", ASCENDING)])
        collection.create_index("group_id")
        seconds = retention_days() * 86400
        current = collection.index_information().get(TTL_INDEX)
        if current and current.get("expireAfterSeconds") != seconds:
            collection.drop_index(TTL_INDEX)  # the configured period changed
        if seconds:
            collection.create_index("started_at", name=TTL_INDEX, expireAfterSeconds=seconds)
    except Exception as error:  # noqa: BLE001
        logger.warning("Tool history indexes not updated: %s", type(error).__name__)


def begin(user_id: str, username: str = "", gated: bool = True) -> None:
    """Start recording. ``gated`` output stays hidden until its run is approved."""
    _group.set({"id": uuid4().hex, "user_id": user_id, "username": username, "gated": gated,
                "agent": "Workflow engine", "last": {}})


def set_agent(name: str) -> None:
    if _group.get() is not None:
        _group.get()["agent"] = name


def fork_agent(name: str) -> None:
    """Give a concurrent task its own agent name and attempt counter.

    Call inside the task: the context variable is then private to it, and its
    first model request is not mistaken for a retry of another task's.
    """
    group = _group.get()
    if group is not None:
        _group.set({**group, "agent": name, "last": {}})


def _write(operation) -> None:
    group = _group.get()
    if group is None or group.get("disabled"):
        return
    try:
        operation(get_collection(COLLECTION))
    except Exception as error:  # noqa: BLE001
        group["disabled"] = True  # do not delay every later call on a dead database
        logger.warning("Tool history not recorded: %s", type(error).__name__)


def _safe(value):
    if value is None:
        return None
    text = value if isinstance(value, str) else json.dumps(value, default=str, indent=2)
    text = redact(text)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n… (truncated)"


def link_run(run_id: str) -> None:
    group = _group.get()
    if group is not None:
        _write(lambda c: c.update_many({"group_id": group["id"]}, {"$set": {"run_id": run_id}}))


@contextmanager
def call(tool: str, category: str, inputs):
    """Record one call. Set ``record["output"]`` inside the block."""
    record: dict = {"output": None, "error": None}
    group = _group.get()
    if group is None:
        yield record
        return
    key = (group["agent"], tool)
    previous, attempt = group["last"].get(key, (None, 0))
    # A second model request by the same agent only happens as a retry.
    if category == "model" and previous:
        _write(lambda c: c.update_one({"_id": previous}, {"$set": {"status": "retried"}}))
    record_id = uuid4().hex
    group["last"][key] = (record_id, attempt + 1)
    _write(lambda c: c.insert_one({
        "_id": record_id, "group_id": group["id"], "user_id": group["user_id"], "run_id": None,
        "username": group["username"], "gated": group["gated"],
        "tool_name": tool, "category": category, "agent": group["agent"], "attempt": attempt + 1,
        "status": "running", "started_at": datetime.now(timezone.utc), "input": _safe(inputs),
    }))
    started = time.perf_counter()
    try:
        yield record
    except BaseException as error:
        record["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        _write(lambda c: c.update_one({"_id": record_id}, {"$set": {
            "status": "failed" if record["error"] else "completed",
            "finished_at": datetime.now(timezone.utc),
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "output": _safe(record["output"]), "error": _safe(record["error"]),
        }}))


def tracked(tool: str, category: str = "workflow"):
    """Decorator form of ``call`` for existing synchronous functions."""
    def decorate(func):
        signature = inspect.signature(func)

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if _group.get() is None:
                return func(*args, **kwargs)
            with call(tool, category, dict(signature.bind(*args, **kwargs).arguments)) as record:
                record["output"] = func(*args, **kwargs)
            return record["output"]
        return wrapper
    return decorate


def _iso(value):
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


def _scope(user_id: str | None) -> dict:
    """Records the caller may see; ``user_id=None`` means every user (admin)."""
    query: dict = {} if user_id is None else {"user_id": user_id}
    days = retention_days()
    if days:  # hide expired records before MongoDB's background sweep removes them
        query["started_at"] = {"$gte": datetime.now(timezone.utc) - timedelta(days=days)}
    return query


def _close_stale(scope: dict) -> None:
    cutoff = datetime.now(timezone.utc) - STALE_AFTER
    get_collection(COLLECTION).update_many(
        {"$and": [scope, {"status": "running", "started_at": {"$lt": cutoff}}]},
        {"$set": {"status": "failed",
                  "error": "No completion was recorded. The server may have restarted."}})


def _summary(row: dict) -> dict:
    return {
        "id": row["_id"], "tool_name": row["tool_name"], "category": row["category"],
        "agent": row["agent"], "attempt": row["attempt"], "status": row["status"],
        "username": row.get("username") or None, "run_id": row.get("run_id"),
        "started_at": _iso(row["started_at"]), "finished_at": _iso(row.get("finished_at")),
        "duration_ms": row.get("duration_ms"),
    }


def _is(status: str) -> dict:
    return {"$sum": {"$cond": [{"$eq": ["$status", status]}, 1, 0]}}


def query(user_id: str | None, *, page: int = 1, page_size: int = 25,
          agent: str = "", tool: str = "", status: str = "", username: str = "") -> dict:
    """One page of summaries (no inputs, outputs or errors) with totals."""
    collection = get_collection(COLLECTION)
    scope = _scope(user_id)
    _close_stale(scope)
    wanted = {"agent": agent, "tool_name": tool, "status": status, "username": username}
    match = {**scope, **{key: value for key, value in wanted.items() if value}}
    total = collection.count_documents(match)
    page = max(1, min(page, -(-total // page_size) or 1))
    rows = (collection.find(match, {"input": 0, "output": 0, "error": 0})
            .sort([("started_at", DESCENDING), ("_id", DESCENDING)])
            .skip((page - 1) * page_size).limit(page_size))
    performance = collection.aggregate([
        {"$match": match},
        {"$group": {"_id": "$tool_name", "calls": {"$sum": 1},
                    "average_ms": {"$avg": "$duration_ms"}, "slowest_ms": {"$max": "$duration_ms"},
                    **{name: _is(name) for name in STATUSES}}},
        {"$sort": {"_id": 1}},
    ])
    counts = {name: 0 for name in STATUSES}
    for row in collection.aggregate([{"$match": scope}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
        counts[row["_id"]] = row["n"]
    newest = collection.find_one(scope, {"started_at": 1}, sort=[("started_at", DESCENDING)])
    return {
        "items": [_summary(row) for row in rows],
        "total": total, "page": page, "page_size": page_size, "counts": counts,
        "performance": [{"tool_name": row.pop("_id"), **row} for row in performance],
        "agents": sorted(collection.distinct("agent", scope)),
        "tools": sorted(collection.distinct("tool_name", scope)),
        "users": sorted(filter(None, collection.distinct("username", scope))) if user_id is None else [],
        "latest_started_at": _iso(newest["started_at"]) if newest else None,
    }


def get_one(record_id: str, user_id: str | None, reviews) -> dict | None:
    """Full record, or None if it does not exist or belongs to someone else.

    Owners see gated content only for approved, not manually replaced runs.
    Admins (``user_id=None``) see content only where it was never gated-and-unsaved:
    that is, for records linked to a run they can already review.
    """
    scope = _scope(user_id)
    _close_stale(scope)
    row = get_collection(COLLECTION).find_one({**scope, "_id": record_id})
    if row is None:
        return None
    review = reviews.find_one({"run_id": row["run_id"], "user_id": row["user_id"]},
                              {"status": 1, "review_action": 1, "awaiting_publication": 1}) if row.get("run_id") else None
    if user_id is None:
        shown = review is not None
    else:
        shown = not row.get("gated", True) or bool(
            review and review_status_of(review) == "published" and review.get("review_action") != "manual")
    text = {key: redact(row[key]) if row.get(key) else None for key in ("input", "output", "error")}
    if not shown:
        text["input"] = text["output"] = None
    return {**_summary(row), **text, "withheld": not shown}
