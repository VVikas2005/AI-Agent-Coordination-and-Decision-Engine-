"""Check whether a cost fits within a budget (same currency)."""

import math


def check_budget(cost: float, budget: float) -> dict:
    if not _valid(cost) or not _valid(budget):
        return {
            "success": False,
            "data": None,
            "error": "cost and budget must be numbers, 0 or more.",
        }
    remaining = round(budget - cost, 2)
    return {
        "success": True,
        "data": {"within_budget": cost <= budget, "remaining": remaining},
        "error": None,
    }


def _valid(value) -> bool:
    return type(value) in (int, float) and 0 <= value <= 1e15 and math.isfinite(value)
