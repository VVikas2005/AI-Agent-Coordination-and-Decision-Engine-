"""Dependency graph, branch conditions and safe execution for the agent workflow.

The five agents keep their roles. ``NODES`` records which outputs each step
actually reads. Two follow-up tasks of the Research Agent run only when its
findings call for them; they do not read each other, so they run concurrently
and are merged before the Analysis Agent starts.
"""
from __future__ import annotations

import asyncio
import os
import urllib.error
from typing import Any

from backend.llm.ollama_client import OllamaHTTPError, OllamaUnavailable
from backend.workflow.json_utils import as_list, as_text

FOLLOW_UP_RESEARCH = "followup_research"
VERIFICATION = "verification"


def _node(node_id: str, agent_id: str, label: str, depends_on: list[str], kind: str = "agent", when: str = "") -> dict:
    return {"id": node_id, "agent_id": agent_id, "label": label,
            "depends_on": depends_on, "kind": kind, "when": when}


NODES: list[dict] = [
    _node("planning", "planning", "Planning", []),
    _node("research", "research", "Research", ["planning"]),
    _node(FOLLOW_UP_RESEARCH, "research", "Additional research", ["research"], "follow_up",
          "Research reports a critical information gap"),
    _node(VERIFICATION, "research", "Verification", ["research"], "follow_up",
          "Research reports contradictions or unverified claims"),
    _node("analysis", "analysis", "Analysis", ["planning", "research", FOLLOW_UP_RESEARCH, VERIFICATION]),
    _node("decision", "decision", "Decision", ["planning", "research", "analysis"]),
    _node("response", "response", "Response Generation", ["planning", "research", "analysis", "decision"]),
    _node("human_review", "", "Human review", ["response"], "route",
          "The review rules require an administrator"),
    _node("publish", "", "Publish to user", ["response"], "route", "No review is required"),
]
NODE_BY_ID = {node["id"]: node for node in NODES}


class AgentTimeout(RuntimeError):
    """A step exceeded its deadline. It is never retried automatically."""


def _env_int(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return max(low, min(high, value))


def task_timeout_seconds() -> int:
    """Deadline for one step, including its own repair and correction calls."""
    return _env_int("WORKFLOW_TASK_TIMEOUT_SECONDS", 480, 5, 3600)


def max_parallel() -> int:
    """How many follow-up tasks may call the model at the same time."""
    return _env_int("WORKFLOW_MAX_PARALLEL", 2, 1, 4)


async def with_deadline(awaitable, label: str):
    seconds = task_timeout_seconds()
    try:
        return await asyncio.wait_for(awaitable, seconds)
    except asyncio.TimeoutError as error:
        # The HTTP request already sent cannot be recalled from its thread, so
        # starting another attempt could run the same generation twice.
        raise AgentTimeout(f"{label} exceeded the {seconds}s step deadline.") from error


def is_safe_to_retry(error: Exception) -> bool:
    """True only when the model server did not process the request."""
    if isinstance(error, OllamaHTTPError):
        return error.status_code in {429, 502, 503}
    if isinstance(error, OllamaUnavailable):
        cause = error.__cause__
        return isinstance(cause, urllib.error.URLError) and isinstance(cause.reason, ConnectionRefusedError)
    return False


def follow_up_conditions(research: dict[str, Any]) -> dict[str, tuple[bool, str]]:
    """Evaluate both branch conditions on the Research Agent's actual output.

    Reasons contain counts only, because they are visible before review.
    """
    if not isinstance(research, dict) or "error" in research:
        skipped = (False, "Research produced no usable output")
        return {FOLLOW_UP_RESEARCH: skipped, VERIFICATION: skipped}
    critical = sum(
        1 for item in research.get("missing_information") or []
        if isinstance(item, dict) and as_text(item.get("priority")).casefold() == "critical"
    )
    conflicts = len(as_list(research.get("contradictions")))
    claims = len(as_list(research.get("unverified_claims")))
    return {
        FOLLOW_UP_RESEARCH: (critical > 0, f"{critical} critical information gap(s)"),
        VERIFICATION: (conflicts + claims > 0,
                       f"{conflicts} contradiction(s), {claims} unverified claim(s)"),
    }
