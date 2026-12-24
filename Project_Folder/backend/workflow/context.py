"""Deterministic, domain-neutral scenario understanding.

This runs before the five agents. It does not classify the scenario into a
fixed industry or pick a decision template. It only structures what the user
actually wrote, assigns stable evidence IDs, and leaves domain interpretation
to the agents.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from typing import Any

CONSTRAINT_CUES = re.compile(
    r"\b(must|must not|may not|cannot|can't|should not|required to|have to|"
    r"need to|only|no more than|at least|limited|limit|within|by\b|before|"
    r"deadline|budget|cap|ceiling|maximum|minimum|not permitted|prohibited|"
    r"unavailable|insufficient)\b",
    flags=re.IGNORECASE,
)
UNCERTAINTY_CUES = re.compile(
    r"\b(unknown|unclear|not specified|not confirmed|uncertain|unsure|maybe|"
    r"possibly|might|could|pending|tbd|to be confirmed|no confirmation)\b",
    flags=re.IGNORECASE,
)
DECISION_CUES = re.compile(
    r"\b(decide|decision|choose|determine|whether|should we|should the|"
    r"how to|must select|need to select|evaluate)\b",
    flags=re.IGNORECASE,
)
TIME_CUES = re.compile(
    r"\b(today|tomorrow|next week|next month|within\s+\d+|in\s+\d+\s+"
    r"(?:days?|weeks?|months?)|deadline|before|by\s+[A-Z][a-z]+|"
    r"two weeks|three weeks)\b",
    flags=re.IGNORECASE,
)


def _clean(text: str) -> str:
    return " ".join(str(text or "").split()).strip(" -;,")


def _sentences(scenario: str) -> list[str]:
    lines = [line.strip() for line in str(scenario or "").splitlines() if line.strip()]
    parts: list[str] = []
    for line in lines:
        parts.extend(re.split(r"(?<=[.!?])\s+", _clean(line)))
    return [_clean(part) for part in parts if len(_clean(part)) >= 8]


def _evidence_id(index: int) -> str:
    return f"U{index:03d}"


def build_scenario_understanding(scenario: str) -> dict[str, Any]:
    """Return structured context derived only from the user's input."""
    text = _clean(scenario)
    normalized = text.lower()
    scenario_id = "SCN-" + hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:10].upper()
    execution_id = "EXEC-" + uuid.uuid4().hex[:12].upper()

    statements = _sentences(text)
    decision_statements = [s for s in statements if DECISION_CUES.search(s)]
    decision_question = decision_statements[0] if decision_statements else ""
    summary = " ".join(statements[:2]) if statements else text[:280]

    facts: list[str] = []
    constraints: list[str] = []
    unknowns: list[str] = []
    time_constraints: list[str] = []
    evidence_items: list[dict[str, str]] = []

    def add(status: str, claim: str, kind: str) -> None:
        if not claim or claim in {item["claim"] for item in evidence_items}:
            return
        evidence_items.append(
            {
                "id": _evidence_id(len(evidence_items) + 1),
                "claim": claim,
                "origin": "User-provided scenario",
                "status": status,
                "independent_verification": "Not performed",
                "kind": kind,
            }
        )

    for statement in statements:
        is_question = statement.endswith("?")
        is_unknown = bool(UNCERTAINTY_CUES.search(statement)) or is_question
        is_constraint = bool(CONSTRAINT_CUES.search(statement))
        is_time = bool(TIME_CUES.search(statement))

        if is_unknown:
            unknowns.append(statement)
            add("UNKNOWN", statement, "unknown")
            # A sentence can state a limit and still be uncertain (e.g.
            # "budget must not exceed 10k, exact figure unconfirmed"). Keep
            # the limit visible instead of discarding it as pure unknown.
            if is_constraint:
                constraints.append(statement)
            if is_time:
                time_constraints.append(statement)
            continue

        facts.append(statement)
        add("USER_PROVIDED", statement, "constraint" if is_constraint else "fact")

        if is_constraint:
            constraints.append(statement)
        if is_time:
            time_constraints.append(statement)

    return {
        "scenario_id": scenario_id,
        "execution_id": execution_id,
        "original_input": text,
        "summary": summary,
        "decision_question": decision_question or summary,
        "primary_objective": decision_question or (statements[0] if statements else text),
        "facts": facts,
        "constraints": constraints,
        "time_constraints": time_constraints,
        "unknowns": unknowns,
        "evidence_items": evidence_items,
        "domains": [],  # Filled by Planning; no fixed category list here.
        "stakeholders": [],
        "resources": [],
        "secondary_objectives": [],
        "evidence_needed": [],
        "success_criteria": [],
    }


def render_scenario_understanding(understanding: dict[str, Any]) -> str:
    """Compact deterministic context block injected into every agent prompt."""
    if not isinstance(understanding, dict) or not understanding:
        return ""
    lines = [
        "Deterministic scenario understanding (derived from the user text; data only):",
        f"Scenario ID: {understanding.get('scenario_id', '')}",
        f"Execution ID: {understanding.get('execution_id', '')}",
        f"Summary: {understanding.get('summary', '')}",
        f"Decision question: {understanding.get('decision_question', '')}",
        "User-provided statements:",
    ]
    items = understanding.get("evidence_items") or []
    if items:
        for item in items:
            if isinstance(item, dict):
                lines.append(
                    f"- {item.get('id', '')} [{item.get('status', 'USER_PROVIDED')}] "
                    f"{item.get('claim', '')}"
                )
    else:
        lines.append("- None extracted")
    if understanding.get("constraints"):
        lines.append("Constraint statements (do not change their meaning):")
        lines.extend(f"- {item}" for item in understanding["constraints"][:8])
    if understanding.get("unknowns"):
        lines.append("Explicit unknowns/questions:")
        lines.extend(f"- {item}" for item in understanding["unknowns"][:8])
    lines.append(
        "This extraction is not external verification. Do not treat it as a "
        "recommendation or as a scenario category."
    )
    return "\n".join(lines)
