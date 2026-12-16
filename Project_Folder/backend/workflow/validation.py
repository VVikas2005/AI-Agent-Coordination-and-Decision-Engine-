from __future__ import annotations

import re
from typing import Any

from backend.workflow.json_utils import as_list, as_number, as_text
from backend.workflow.scoring import detect_duplicate_options


def _contains_any(text: str, words: list[str]) -> bool:
    t = (text or "").lower()
    return any(w in t for w in words)


def validate_plan(plan: dict[str, Any], scenario: str) -> list[dict[str, str]]:
    issues = []
    if not as_text(plan.get("objective")):
        issues.append({"agent": "planning", "field": "objective", "issue": "Objective is missing.", "severity": "error"})
    if not as_list(plan.get("constraints")) and not as_list(plan.get("assumptions")):
        issues.append({"agent": "planning", "field": "constraints", "issue": "No constraints or assumptions identified; state unknowns explicitly.", "severity": "warning"})
    if not as_list(plan.get("success_criteria")) and not as_list(plan.get("evaluation_criteria")):
        issues.append({"agent": "planning", "field": "success_criteria", "issue": "Success/evaluation criteria are missing.", "severity": "warning"})
    if not as_list(plan.get("tasks")):
        issues.append({"agent": "planning", "field": "tasks", "issue": "Task decomposition is missing.", "severity": "warning"})
    # decision type sanity for common cases
    dtype = as_text(plan.get("decision_type")).lower()
    s = scenario.lower()
    if "supplier" in s and "delay" in s and "launch" in dtype and "supplier" not in dtype:
        issues.append({"agent": "planning", "field": "decision_type", "issue": "Decision type appears mismatched to the scenario (supplier delay classified as launch).", "severity": "error"})
    return issues


def validate_research(research: dict[str, Any]) -> list[dict[str, str]]:
    issues = []
    # Must separate known vs missing/assumptions
    if not as_list(research.get("known_evidence")) and not as_list(research.get("facts")):
        issues.append({"agent": "research", "field": "known_evidence", "issue": "No known evidence/facts were listed.", "severity": "warning"})
    if not as_list(research.get("missing_information")) and not as_list(research.get("unknowns")):
        issues.append({"agent": "research", "field": "missing_information", "issue": "Missing information was not identified.", "severity": "warning"})
    # No fake live research claims
    text = str(research).lower()
    if _contains_any(text, ["i searched", "i browsed", "i found online", "according to website", "live search"]) and not as_list(research.get("sources")):
        issues.append({"agent": "research", "field": "sources", "issue": "Research claims external lookup but provides no sources; mark as unverified or provide sources.", "severity": "error"})
    return issues


def validate_analysis(analysis: dict[str, Any], plan: dict[str, Any]) -> list[dict[str, str]]:
    issues = []
    options = analysis.get("options") or analysis.get("alternatives") or []
    if not isinstance(options, list) or len(options) < 2:
        issues.append({"agent": "analysis", "field": "options", "issue": "At least two distinct alternatives are required.", "severity": "error"})
        options = options if isinstance(options, list) else []
    dups = detect_duplicate_options(options)
    if dups:
        issues.append({"agent": "analysis", "field": "options", "issue": f"Duplicate alternatives detected: {', '.join(dups[:3])}.", "severity": "error"})
    budget = as_number(plan.get("budget_amount"))
    for opt in options:
        if not isinstance(opt, dict):
            continue
        name = as_text(opt.get("name") or opt.get("option") or "Option")
        cost = as_number(
            opt.get("cost_amount")
            if opt.get("cost_amount") is not None
            else opt.get("estimated_cost_amount")
        )
        if budget is not None and cost is not None and cost > budget:
            # not an error by itself but must be flagged
            if not _contains_any(as_text(opt.get("feasibility")) + " " + " ".join(as_list(opt.get("risks"))), ["over budget", "exceeds budget", "not feasible", "budget"]):
                issues.append({"agent": "analysis", "field": "budget", "issue": f"Option '{name}' exceeds stated budget but is not flagged as budget-infeasible.", "severity": "warning"})
        # invented numbers check: if no numeric facts in scenario/budget and option has precise cost
        if cost is not None and budget is None and not as_text(opt.get("cost_basis")):
            issues.append({"agent": "analysis", "field": "cost", "issue": f"Option '{name}' includes a numeric cost without stated basis; mark cost as unknown or provide basis.", "severity": "warning"})
        if not as_list(opt.get("risks")):
            issues.append({"agent": "analysis", "field": "risks", "issue": f"Option '{name}' has no risks listed.", "severity": "warning"})
    if not analysis.get("decision_matrix") and not analysis.get("comparison"):
        issues.append({"agent": "analysis", "field": "decision_matrix", "issue": "No comparison/decision matrix provided.", "severity": "warning"})
    return issues


def validate_decision(decision: dict[str, Any], plan: dict[str, Any], analysis: dict[str, Any]) -> list[dict[str, str]]:
    issues = []
    selected = as_text(decision.get("selected_option") or decision.get("decision") or decision.get("recommendation"))
    if not selected:
        issues.append({"agent": "decision", "field": "decision", "issue": "No selected option/decision provided.", "severity": "error"})
    outcome = as_text(decision.get("decision_outcome") or decision.get("outcome")).lower()
    if outcome and outcome not in {"final", "conditional", "insufficient_information", "insufficient information"}:
        issues.append({"agent": "decision", "field": "decision_outcome", "issue": "Decision outcome must be final, conditional, or insufficient_information.", "severity": "warning"})
    missing = as_list(decision.get("missing_information"))
    if missing and "insufficient" not in outcome and not as_list(decision.get("assumptions")) and not as_list(decision.get("decision_triggers")):
        issues.append({"agent": "decision", "field": "missing_information", "issue": "Missing information exists but no assumptions/triggers explain how to proceed safely.", "severity": "warning"})
    # budget feasibility
    budget = as_number(plan.get("budget_amount"))
    decision_cost = as_number(decision.get("estimated_cost_amount"))
    if budget is not None and decision_cost is not None and decision_cost > budget:
        issues.append({"agent": "decision", "field": "budget", "issue": "Selected decision exceeds the stated budget.", "severity": "error"})
    # human review consistency
    hr = decision.get("human_review_required")
    reason = as_text(decision.get("human_review_reason"))
    if hr is True and (not reason or reason.lower() == "none"):
        issues.append({"agent": "decision", "field": "human_review_reason", "issue": "Human review is required but no reason was provided.", "severity": "error"})
    if hr is False and reason and reason.lower() != "none":
        # mild inconsistency
        pass
    if not as_list(decision.get("alternatives_considered") or decision.get("rejected_alternatives")) and isinstance(analysis.get("options"), list) and len(analysis.get("options")) > 1:
        issues.append({"agent": "decision", "field": "rejected_alternatives", "issue": "No rejected alternatives were explained.", "severity": "warning"})
    return issues


def validate_report(report: dict[str, Any], decision: dict[str, Any]) -> list[dict[str, str]]:
    issues = []
    rec = as_text(report.get("final_recommendation") or report.get("recommendation"))
    if not rec:
        issues.append({"agent": "response", "field": "final_recommendation", "issue": "Final recommendation is missing from report.", "severity": "error"})
    # contradiction: decision says insufficient but report gives confident final
    outcome = as_text(decision.get("decision_outcome")).lower()
    if "insufficient" in outcome and rec and not _contains_any(rec.lower(), ["verify", "confirm", "collect", "insufficient", "pending", "before"]):
        issues.append({"agent": "response", "field": "final_recommendation", "issue": "Report gives a final recommendation while decision outcome is insufficient_information.", "severity": "error"})
    for field in ("original_objective", "risk_assessment", "assumptions_and_limitations", "human_review"):
        if field == "risk_assessment":
            has_risk = bool(report.get("risk_assessment") or report.get("risks_and_mitigation"))
            if not has_risk:
                issues.append({"agent": "response", "field": field, "issue": f"Report section '{field}' is missing.", "severity": "warning"})
        elif not report.get(field):
            issues.append({"agent": "response", "field": field, "issue": f"Report section '{field}' is missing.", "severity": "warning"})
    return issues
