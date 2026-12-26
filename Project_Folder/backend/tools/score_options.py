"""Tool wrapper around the workflow's existing decision matrix."""

from backend.workflow.scoring import build_decision_matrix

_MAX_ITEMS = 10


def score_options(options: list, criteria: list, constraints: dict) -> dict:
    """Validate the input, then rank the options. Empty criteria use defaults."""
    if not _named_dicts(options) or not options:
        return _fail("options must be 1 to 10 items, each with a name.")
    if not _named_dicts(criteria):
        return _fail("criteria must be up to 10 items, each with a name.")
    if not isinstance(constraints, dict):
        return _fail("constraints must be a dictionary.")
    matrix = build_decision_matrix(options, criteria, constraints)
    return {"success": True, "data": matrix, "error": None}


def _named_dicts(items) -> bool:
    return (
        isinstance(items, list)
        and len(items) <= _MAX_ITEMS
        and all(
            isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and item["name"].strip()
            for item in items
        )
    )


def _fail(error: str) -> dict:
    return {"success": False, "data": None, "error": error}
