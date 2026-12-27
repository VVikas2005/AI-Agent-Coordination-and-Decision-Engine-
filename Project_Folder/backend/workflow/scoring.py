from __future__ import annotations

from db.repository import tool_executions
import re
from typing import Any

from backend.workflow.json_utils import as_list, as_number, as_text, parse_scalar_number


DEFAULT_CRITERIA = [
    {"name": "Goal fit", "weight": 0.30},
    {"name": "Feasibility", "weight": 0.20},
    {"name": "Cost / budget impact", "weight": 0.20},
    {"name": "Risk", "weight": 0.15},
    {"name": "Time / deadline fit", "weight": 0.15},
]


def normalize_weights(criteria: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned = []
    for item in criteria or []:
        name = as_text(item.get("name") if isinstance(item, dict) else item)
        if not name:
            continue
        weight = item.get("weight") if isinstance(item, dict) else None
        # as_number() deliberately rejects negative values (so costs/dates
        # cannot be invented). For weights we must detect negatives explicitly
        # and drop them rather than silently substituting a default weight.
        is_negative = (
            isinstance(weight, (int, float))
            and not isinstance(weight, bool)
            and weight < 0
        ) or (
            isinstance(weight, str)
            and bool(re.match(r"^\s*-\s*\d", weight))
        )
        if is_negative:
            continue
        weight_num = as_number(weight)
        cleaned.append({"name": name, "weight": weight_num if weight_num is not None else 1.0})
    if not cleaned:
        cleaned = [dict(c) for c in DEFAULT_CRITERIA]
    # Invalid weights are dropped, not silently converted to zero (a negative
    # weight previously shifted all other criteria upward).
    cleaned = [c for c in cleaned if c["weight"] >= 0]
    if not cleaned:
        cleaned = [dict(c) for c in DEFAULT_CRITERIA]
    # If weights look like percentages (sum > 1.5), scale down.
    total = sum(c["weight"] for c in cleaned)
    if total <= 0:
        n = len(cleaned)
        return [{"name": c["name"], "weight": round(1 / n, 4)} for c in cleaned]
    if total > 1.5:
        for c in cleaned:
            c["weight"] = c["weight"] / total
        total = 1.0
    # Normalize to sum 1.0
    return [{"name": c["name"], "weight": round(c["weight"] / total, 4)} for c in cleaned]


def _clamp(score: float) -> float:
    return max(0.0, min(5.0, score))


def _text_has_any(text: str, words: list[str]) -> bool:
    t = text.lower()
    return any(w in t for w in words)


def score_option(option: dict[str, Any], criteria: list[dict[str, Any]], constraints: dict[str, Any]) -> dict[str, Any]:
    """Deterministic heuristic score (0-5 per criterion). Transparent, not fake precision."""
    name = as_text(option.get("name") or option.get("option") or "Option")
    desc = " ".join([
        name,
        as_text(option.get("description")),
        " ".join(as_list(option.get("benefits"))),
        " ".join(as_list(option.get("disadvantages"))),
        " ".join(as_list(option.get("risks"))),
        as_text(option.get("feasibility")),
        as_text(option.get("estimated_cost") or option.get("cost")),
    ]).lower()
    risk_text = " ".join(as_list(option.get("risks"))).lower()
    cost_num = _extract_cost(option)
    budget = as_number(constraints.get("budget_amount"))

    scores: dict[str, float] = {}
    for c in criteria:
        cname = c["name"].lower()
        score = 3.0
        if any(k in cname for k in ["cost", "budget", "financial"]):
            if cost_num is None:
                score = 2.5  # unknown
            elif budget is not None and cost_num > budget:
                score = 0.5
            elif budget is not None and cost_num <= budget * 0.5:
                score = 4.5
            elif budget is not None:
                score = 3.5
            elif _text_has_any(desc, ["expensive", "higher price", "costly", "premium"]):
                score = 2.0
            else:
                score = 3.0
        elif any(k in cname for k in ["time", "deadline", "speed", "delivery"]):
            if _text_has_any(desc, ["immediate", "same day", "quick", "fast", "within", "on time"]):
                score = 4.0
            if _text_has_any(desc, ["delay", "late", "weeks", "slow", "postpone"]):
                score = 2.0
        elif any(k in cname for k in ["risk", "safety", "security", "reliability"]):
            high = _text_has_any(risk_text, ["high", "critical", "severe", "security", "data loss", "breach", "safety"])
            med = _text_has_any(risk_text, ["medium", "moderate", "possible", "may"])
            if high:
                score = 1.5
            elif med:
                score = 2.8
            elif risk_text.strip():
                score = 3.8
            else:
                score = 2.5
        elif any(k in cname for k in ["feasibility", "operational", "technical", "practical"]):
            if _text_has_any(desc, ["not feasible", "impossible", "unavailable", "cannot"]):
                score = 1.0
            elif _text_has_any(desc, ["conditional", "depends", "if available", "pending"]):
                score = 2.5
            elif _text_has_any(desc, ["available", "can", "feasible", "existing"]):
                score = 4.0
        elif any(k in cname for k in ["goal", "fit", "impact", "quality", "customer"]):
            if _text_has_any(desc, ["meets", "maintain", "preserve", "protect", "fulfill", "improves"]):
                score = 4.0
            if _text_has_any(desc, ["compromise", "reduce quality", "miss", "fails"]):
                score = 1.5
        scores[c["name"]] = round(_clamp(score), 2)

    weighted = round(sum(scores[c["name"]] * c["weight"] for c in criteria), 3)
    return {"name": name, "scores": scores, "weighted_score": weighted}


def _extract_cost(option: dict[str, Any]) -> float | None:
    # Use one strict parser so scoring and validation agree. Never invent a
    # cost from a date, range, percentage, negative value or open-ended text.
    for key in ("estimated_cost_amount", "cost_amount"):
        num = parse_scalar_number(option.get(key))
        if num is not None:
            return num
    for key in ("estimated_cost", "cost"):
        val = option.get(key)
        num = parse_scalar_number(val)
        if num is None or num == 0:
            continue
        # "Unknown"/free text is not a cost; only accept an explicit numeric
        # amount or one with a currency marker.
        text = as_text(val)
        if num >= 100 or any(marker in text.lower() for marker in ("$", "usd", "inr", "rs", "₹", "eur", "gbp")):
            return num
    return None


@tool_executions.tracked("score_options")
def build_decision_matrix(options: list[dict[str, Any]], criteria: list[dict[str, Any]], constraints: dict[str, Any]) -> dict[str, Any]:
    criteria = normalize_weights(criteria)
    rows = [score_option(opt, criteria, constraints) for opt in (options or [])]
    rows_sorted = sorted(rows, key=lambda r: r["weighted_score"], reverse=True)
    return {
        "criteria": criteria,
        "rows": rows_sorted,
        "note": "Scores are deterministic heuristics based on the stated option/risk/cost text; verify unknown costs and feasibility before acting.",
    }


def detect_duplicate_options(options: list[dict[str, Any]]) -> list[str]:
    seen: dict[str, str] = {}
    duplicates: list[str] = []
    for opt in options or []:
        name = as_text(opt.get("name") or opt.get("option"))
        key = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
        key = " ".join(key.split()[:6])
        if not key:
            continue
        if key in seen:
            duplicates.append(name or key)
        else:
            seen[key] = name
    return duplicates
