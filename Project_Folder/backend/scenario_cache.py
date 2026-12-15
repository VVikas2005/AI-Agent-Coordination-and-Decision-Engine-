"""Exact-match reuse for private scenario results and safe generic answers."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any

from pymongo.database import Database

from backend.workflow.scenario_analysis import (
    _NEGATION_BEFORE_RISK,
    _mandatory_review_reason,
)

CACHE_COLLECTION = "scenario_answer_cache"
_CACHE_VERSION = "1"
_INFORMATIONAL_INTENT = re.compile(
    r"\b(?:asks? how to|asks? where to|asks? what|how to|how do i|how can i|"
    r"where can i|where do i|what is|what are|what steps can someone follow|"
    r"explain how|provide (?:the )?(?:steps|instructions)|steps to)\b",
    re.IGNORECASE,
)
_PERSONAL_DETAILS = re.compile(
    r"\b(?:i am|i'm|my|mine|our|ours|me|customer named|user named|"
    r"my name is|email address|phone number|home address|account number|"
    r"customer id|order id|order number|transaction id|card number|"
    r"passport|social security)\b",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_SHARING_SENSITIVE_TERMS = re.compile(
    r"\b(?:medical|health|safety|injury|fraud|identity theft|account takeover|"
    r"data breach|legal|lawsuit|court|regulatory|discrimination|harassment|"
    r"payment|refund|bank|credit card|financial|transfer)\b",
    re.IGNORECASE,
)


def normalize_scenario(scenario: str) -> str:
    """Normalize whitespace and case for scenario equality checks."""
    return " ".join(scenario.casefold().split())


def scenario_cache_key(scenario: str, model: str) -> str:
    """Build a versioned key so model or cache policy changes invalidate entries."""
    value = f"{_CACHE_VERSION}\0{model.casefold()}\0{normalize_scenario(scenario)}"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def is_shareable_scenario(scenario: str) -> bool:
    """Allow cross-user reuse only for generic, low-risk informational scenarios."""
    if not scenario or len(scenario) > 1200 or any(character.isdigit() for character in scenario):
        return False
    if not _INFORMATIONAL_INTENT.search(scenario):
        return False
    if _PERSONAL_DETAILS.search(scenario) or _EMAIL.search(scenario):
        return False
    if _mandatory_review_reason(scenario):
        return False
    for match in _SHARING_SENSITIVE_TERMS.finditer(scenario):
        prefix = scenario[max(0, match.start() - 45) : match.start()]
        if not _NEGATION_BEFORE_RISK.search(prefix):
            return False
    return True


def get_shared_answer(
    database: Database[dict[str, Any]], cache_key: str
) -> dict[str, Any] | None:
    """Return a globally reusable, already-approved answer."""
    return database[CACHE_COLLECTION].find_one(
        {"cache_key": cache_key, "status": "approved"},
        {"_id": 0},
    )


def store_shared_answer(
    database: Database[dict[str, Any]],
    *,
    cache_key: str,
    model: str,
    recommendation: str,
    agents: list[dict[str, Any]],
) -> None:
    """Store an approved generic answer without retaining its originating user."""
    database[CACHE_COLLECTION].update_one(
        {"cache_key": cache_key},
        {
            "$setOnInsert": {
                "cache_key": cache_key,
                "model": model,
                "recommendation": recommendation,
                "agents": agents,
                "status": "approved",
                "created_at": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )
