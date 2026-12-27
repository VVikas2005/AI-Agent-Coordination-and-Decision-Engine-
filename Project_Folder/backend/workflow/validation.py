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
    if not as_list(plan.get("constraints")) and not as_list(plan.get("mandatory_constraints")):
        issues.append({"agent": "planning", "field": "constraints", "issue": "No constraints were recorded even though constraints may be present in the scenario.", "severity": "warning"})
    if not as_list(plan.get("success_criteria")) and not as_list(plan.get("evaluation_criteria")):
        issues.append({"agent": "planning", "field": "success_criteria", "issue": "Success/evaluation criteria are missing.", "severity": "warning"})
    if not as_list(plan.get("tasks")):
        issues.append({"agent": "planning", "field": "tasks", "issue": "Task decomposition is missing.", "severity": "warning"})
    # Decision type is model-labelled and domain-neutral. Only flag a genuine
    # contradiction: a pure "launch"/"delivery" label for a supplier-delay
    # scenario that names neither delay nor risk. Previously any label
    # containing "launch" produced a false error when "supplier" was absent.
    dtype = as_text(plan.get("decision_type")).lower()
    s = scenario.lower()
    if "supplier" in s and "delay" in s:
        delay_cues = ("delay", "risk", "disrupt", "mitigat", "contingen", "expedit")
        if ("launch" in dtype or "delivery" in dtype) and not any(cue in dtype for cue in delay_cues):
            issues.append({"agent": "planning", "field": "decision_type", "issue": "Decision type labels a supplier delay as a pure launch/delivery decision; include delay/risk framing.", "severity": "warning"})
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
    missing_names: list[str] = []
    for item in research.get("missing_information") or []:
        name = as_text(item.get("item") if isinstance(item, dict) else item)
        key = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
        if key:
            missing_names.append(key)
    unique = set(missing_names)
    if len(unique) != len(missing_names):
        issues.append({"agent": "research", "field": "missing_information", "issue": "Duplicate missing-information items were detected; consolidate them into one actionable item.", "severity": "error"})
    for item in research.get("missing_information") or []:
        if isinstance(item, dict):
            if not as_text(item.get("why_it_matters")):
                issues.append({"agent": "research", "field": "missing_information", "issue": f"Missing item '{as_text(item.get('item'))}' does not explain why it matters.", "severity": "warning"})
            if not as_text(item.get("how_to_verify")):
                issues.append({"agent": "research", "field": "missing_information", "issue": f"Missing item '{as_text(item.get('item'))}' does not explain how to verify it.", "severity": "warning"})
            if not as_text(item.get("owner")):
                issues.append({"agent": "research", "field": "missing_information", "issue": f"Missing item '{as_text(item.get('item'))}' has no responsible verifier.", "severity": "warning"})
            if not as_text(item.get("affects_alternative")):
                issues.append({"agent": "research", "field": "missing_information", "issue": f"Missing item '{as_text(item.get('item'))}' does not state which alternative or decision it affects.", "severity": "warning"})
    for item in research.get("verification_actions") or []:
        if isinstance(item, dict):
            name = as_text(item.get("item") or item.get("what"))
            if not name:
                issues.append({"agent": "research", "field": "verification_actions", "issue": "A verification action lacks the item to verify.", "severity": "warning"})
            if not as_text(item.get("how")):
                issues.append({"agent": "research", "field": "verification_actions", "issue": f"Verification action '{name}' lacks a specific verification method.", "severity": "warning"})
            if not as_text(item.get("owner")):
                issues.append({"agent": "research", "field": "verification_actions", "issue": f"Verification action '{name}' lacks an accountable owner.", "severity": "warning"})
    for finding in research.get("research_findings") or []:
        if isinstance(finding, dict):
            status = as_text(finding.get("evidence_status") or finding.get("status")).lower()
            if status not in {"verified", "inferred", "unverified", "unknown"}:
                issues.append({"agent": "research", "field": "research_findings", "issue": "Finding evidence_status must be verified, inferred, unverified, or unknown.", "severity": "warning"})
            if status == "verified" and not as_text(finding.get("source_or_reference")) and not as_text(finding.get("evidence_basis")):
                issues.append({"agent": "research", "field": "research_findings", "issue": "A verified finding lacks evidence basis or source.", "severity": "error"})
    evidence_confidence = as_text(research.get("evidence_confidence")).lower()
    if evidence_confidence and evidence_confidence not in {"high", "medium", "low"}:
        issues.append({"agent": "research", "field": "evidence_confidence", "issue": "Evidence confidence must be high, medium, or low.", "severity": "error"})
    if evidence_confidence == "high" and (research.get("missing_information") or research.get("contradictions")):
        issues.append({"agent": "research", "field": "evidence_confidence", "issue": "High evidence confidence conflicts with material missing information or contradictions.", "severity": "warning"})
    for source in research.get("sources") or []:
        if isinstance(source, dict):
            if not as_text(source.get("name")) or not as_text(source.get("reference")):
                issues.append({"agent": "research", "field": "sources", "issue": "A source entry lacks both name and reference.", "severity": "warning"})
    return issues


def _requires_alternatives(scenario: str | None) -> bool:
    if not scenario:
        return True
    text = scenario.casefold()
    if re.search(r"\b(?:choose|decide|compare|which|should|recommend|evaluate|best|trade[- ]?off)\b", text):
        return True
    if re.search(r"\b(?:check|status|track|lookup|look up|find out|where is|tell me|what is|what's)\b", text):
        return False
    return True


def is_informational_request(scenario: str) -> bool:
    return not _requires_alternatives(scenario)


def validate_analysis(
    analysis: dict[str, Any],
    plan: dict[str, Any],
    scenario: str | None = None,
) -> list[dict[str, str]]:
    issues = []
    options = analysis.get("options") or analysis.get("alternatives") or []
    if not isinstance(options, list):
        options = []
    if len(options) < 2 and _requires_alternatives(scenario):
        issues.append({"agent": "analysis", "field": "options", "issue": "At least two distinct alternatives are required.", "severity": "error"})
    dups = detect_duplicate_options(options)
    if dups:
        issues.append({"agent": "analysis", "field": "options", "issue": f"Duplicate alternatives detected: {', '.join(dups[:3])}.", "severity": "error"})
    roots = as_list(analysis.get("root_causes"))
    if not roots:
        issues.append({"agent": "analysis", "field": "root_causes", "issue": "Root-cause analysis is empty; state confirmed causes or the uncertainty explicitly.", "severity": "error"})
    hypotheses = analysis.get("root_cause_hypotheses") or []
    for hypothesis in hypotheses:
        if isinstance(hypothesis, dict):
            classification = as_text(hypothesis.get("classification")).lower()
            if classification not in {"confirmed", "probable", "possible", "unknown"}:
                issues.append({"agent": "analysis", "field": "root_cause_hypotheses", "issue": "Root-cause classification must be confirmed, probable, possible, or unknown.", "severity": "error"})
            if not as_text(hypothesis.get("evidence")):
                issues.append({"agent": "analysis", "field": "root_cause_hypotheses", "issue": "A root-cause hypothesis lacks supporting evidence or an explicit evidence gap.", "severity": "warning"})
    financial = as_text(analysis.get("financial_analysis"))
    if re.search(r"\b(cost|budget|revenue|investment|loss|expense|profit|financial)\b", str(scenario or ""), re.I) and not financial:
        issues.append({"agent": "analysis", "field": "financial_analysis", "issue": "The scenario involves finance but no financial analysis framework is present.", "severity": "warning"})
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
        if cost is not None and cost < 0:
            issues.append({"agent": "analysis", "field": "budget", "issue": f"Option '{name}' has a negative cost; costs must be non-negative.", "severity": "error"})
        if budget is not None and cost is not None and cost > budget:
            # not an error by itself but must be flagged
            if not _contains_any(as_text(opt.get("feasibility")) + " " + " ".join(as_list(opt.get("risks"))), ["over budget", "exceeds budget", "not feasible", "budget"]):
                issues.append({"agent": "analysis", "field": "budget", "issue": f"Option '{name}' exceeds stated budget but is not flagged as budget-infeasible.", "severity": "warning"})
        # invented numbers check: a numeric cost always needs a stated basis
        if cost is not None and not as_text(opt.get("cost_basis")):
            issues.append({"agent": "analysis", "field": "cost", "issue": f"Option '{name}' includes a numeric cost without stated basis; mark cost as unknown or provide basis.", "severity": "warning"})
        if not as_list(opt.get("risks")):
            issues.append({"agent": "analysis", "field": "risks", "issue": f"Option '{name}' has no risks listed.", "severity": "warning"})
    if not analysis.get("decision_matrix") and not analysis.get("comparison"):
        issues.append({"agent": "analysis", "field": "decision_matrix", "issue": "No comparison/decision matrix provided.", "severity": "warning"})
    return issues


def validate_decision(decision: dict[str, Any], plan: dict[str, Any], analysis: dict[str, Any]) -> list[dict[str, str]]:
    issues = []
    human_level = as_text(decision.get("human_review_level")).lower().replace(" ", "_")
    human_required = decision.get("human_review_required") is True
    if human_level not in {"required", "recommended", "not_required"}:
        issues.append({"agent": "decision", "field": "human_review_level", "issue": "Human review level must be required, recommended, or not_required.", "severity": "error"})
    if human_required and human_level == "not_required":
        issues.append({"agent": "decision", "field": "human_review_level", "issue": "A required human review cannot be marked not_required.", "severity": "error"})
    if not human_required and human_level == "required":
        issues.append({"agent": "decision", "field": "human_review_level", "issue": "Human review_required and human_review_level are contradictory.", "severity": "error"})
    for metric in decision.get("success_metrics") or []:
        if isinstance(metric, dict):
            if not as_text(metric.get("metric")):
                issues.append({"agent": "decision", "field": "success_metrics", "issue": "A success metric lacks a metric name.", "severity": "warning"})
            if not as_text(metric.get("method")):
                issues.append({"agent": "decision", "field": "success_metrics", "issue": "A success metric lacks a measurement method.", "severity": "warning"})
    for step in as_list(decision.get("next_steps")):
        lowered = step.lower()
        if re.fullmatch(r"(?:review|verify|check|confirm)\s+(?:the\s+)?(?:report|necessary facts|facts|information)\.?", lowered):
            issues.append({"agent": "decision", "field": "next_steps", "issue": f"Generic implementation action '{step}' must name the exact action, owner, or verification method.", "severity": "warning"})
    selected = as_text(decision.get("selected_option") or decision.get("decision") or decision.get("recommendation"))
    if not selected:
        issues.append({"agent": "decision", "field": "decision", "issue": "No selected option/decision provided.", "severity": "error"})
    options = [o for o in (analysis.get("options") or []) if isinstance(o, dict)]
    selected_option = next(
        (o for o in options if as_text(o.get("name")).casefold() in selected.casefold()
         and as_text(o.get("name"))),
        None,
    )
    if options and selected_option is None:
        issues.append({"agent": "decision", "field": "selected_option", "issue": "Selected option does not match any alternative from the Analysis Agent.", "severity": "warning"})
    if selected_option is not None:
        risks = [r for r in (selected_option.get("risks") or []) if isinstance(r, dict)]
        high_risks = [r for r in risks if as_text(r.get("severity")).lower() in {"high", "critical"}]
        mitigation_text = " ".join(as_text(r.get("mitigation")) for r in high_risks).strip()
        # A concrete mitigation does not have to use one of a fixed set of
        # keywords (e.g. "contact alternative suppliers" is a valid action).
        # Only empty/placeholder mitigation is a consistency error.
        fallback_mitigations = " ".join(as_list(decision.get("mitigations")) + as_list(decision.get("decision_triggers"))).strip()
        generic = {"", "none", "n/a", "na", "unknown", "tbd", "not specified"}
        effective = mitigation_text or fallback_mitigations
        if high_risks and (effective.lower() in generic or len(effective) < 8):
            issues.append({"agent": "decision", "field": "risk_consistency", "issue": "Selected option carries high/critical risks without a concrete mitigation or review trigger.", "severity": "error"})
        violations = as_list(selected_option.get("constraint_violations"))
        mandatory = [c for c in as_list(plan.get("mandatory_constraints"))]
        if violations and mandatory:
            issues.append({"agent": "decision", "field": "constraint_check", "issue": "Selected option is marked as violating a mandatory constraint; do not recommend it as final.", "severity": "error"})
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
    report_level = as_text(report.get("human_review_level")).lower().replace(" ", "_")
    decision_level = as_text(decision.get("human_review_level")).lower().replace(" ", "_")
    if report_level and decision_level and report_level != decision_level:
        issues.append({"agent": "response", "field": "human_review_level", "issue": "Report human-review level contradicts the Decision Agent.", "severity": "error"})
    if (
        as_list(report.get("implementation_roadmap"))
        and not as_list(report.get("reassessment_triggers"))
        and not as_list(decision.get("reassessment_triggers"))
    ):
        issues.append({"agent": "response", "field": "reassessment_triggers", "issue": "No reassessment triggers were identified.", "severity": "warning"})
    return issues


def validate_final_quality(
    scenario: str,
    plan: dict[str, Any],
    analysis: dict[str, Any],
    decision: dict[str, Any],
    report: dict[str, Any],
) -> list[dict[str, str]]:
    """Deterministic final quality gate before a report is exposed."""
    issues: list[dict[str, str]] = []
    objective = as_text(plan.get("objective") or plan.get("primary_objective"))
    recommendation = as_text(report.get("final_recommendation") or decision.get("decision"))
    if objective and recommendation and len(recommendation) < 12:
        issues.append({"agent": "quality", "field": "recommendation", "issue": "The final recommendation is too short to address the stated objective.", "severity": "error"})
    if not as_list(report.get("missing_information")) and not as_list(plan.get("explicit_facts")):
        issues.append({"agent": "quality", "field": "evidence", "issue": "No verified facts or missing-information list establishes the evidence basis.", "severity": "warning"})
    if not as_list(analysis.get("options")):
        issues.append({"agent": "quality", "field": "alternatives", "issue": "No realistic alternatives were evaluated.", "severity": "error"})
    if not as_list(report.get("implementation_roadmap")):
        issues.append({"agent": "quality", "field": "implementation_roadmap", "issue": "The recommendation lacks actionable implementation steps.", "severity": "warning"})
    if not as_list(report.get("reassessment_triggers")):
        issues.append({"agent": "quality", "field": "reassessment_triggers", "issue": "The recommendation lacks reassessment conditions.", "severity": "warning"})
    if re.search(r"\b(cost|budget|revenue|investment|expense|financial|profit|loss)\b", scenario, re.I):
        if not as_text(analysis.get("financial_analysis")) and not as_text(report.get("financial_and_operational_impact")):
            issues.append({"agent": "quality", "field": "financial_analysis", "issue": "The financial scenario lacks a traceable financial analysis or explicit data-gap statement.", "severity": "warning"})
    report_level = as_text(report.get("human_review_level")).lower().replace(" ", "_")
    decision_level = as_text(decision.get("human_review_level")).lower().replace(" ", "_")
    if report_level and decision_level and report_level != decision_level:
        issues.append({"agent": "quality", "field": "human_governance", "issue": "Final report approval status contradicts the Decision Agent.", "severity": "error"})
    if as_text(decision.get("confidence")).lower() == "high" and (
        as_list(report.get("missing_information"))
        or as_list(decision.get("missing_information"))
    ):
        issues.append({"agent": "quality", "field": "confidence", "issue": "High confidence is inconsistent with unresolved material missing information.", "severity": "warning"})
    rec = as_text(report.get("final_recommendation") or report.get("recommendation"))
    if not rec:
        issues.append({"agent": "response", "field": "final_recommendation", "issue": "Final recommendation is missing from report.", "severity": "error"})
    # Any non-final outcome must carry conditional/verification language.
    outcome = as_text(decision.get("decision_outcome")).lower()
    provisional = ("insufficient", "conditional", "escalation", "reject", "deferred")
    conditional_language = ["verif", "confirm", "collect", "insufficient", "pending", "before", "if ", "conditional", "review", "reassess", "trigger"]
    if any(k in outcome for k in provisional) and rec and not _contains_any(rec.lower(), conditional_language):
        issues.append({"agent": "response", "field": "final_recommendation", "issue": "Report gives an unconditional recommendation while the decision outcome is provisional.", "severity": "error"})
    # Report recommendation must name the Decision Agent's selected option.
    selected = as_text(decision.get("selected_option"))
    decision_text = as_text(decision.get("decision"))
    # The Decision Agent may phrase the decision as a full sentence rather
    # than repeating the option label. Either form is a consistent handoff.
    if selected and rec and selected.casefold() not in rec.casefold() and decision_text.casefold() not in rec.casefold():
        issues.append({"agent": "response", "field": "final_recommendation", "issue": "Report recommendation names a different option than the Decision Agent selected.", "severity": "warning"})
    for field in ("original_objective", "risk_assessment", "assumptions_and_limitations", "human_review"):
        if field == "risk_assessment":
            has_risk = bool(report.get("risk_assessment") or report.get("risks_and_mitigation"))
            if not has_risk:
                issues.append({"agent": "response", "field": field, "issue": f"Report section '{field}' is missing.", "severity": "warning"})
        elif not report.get(field):
            issues.append({"agent": "response", "field": field, "issue": f"Report section '{field}' is missing.", "severity": "warning"})
    missing = as_list(report.get("missing_information"))
    missing_keys = [
        re.sub(r"[^a-z0-9]+", " ", item.lower()).strip()
        for item in missing
        if item.strip()
    ]
    if len(missing_keys) != len(set(missing_keys)):
        issues.append({"agent": "response", "field": "missing_information", "issue": "Duplicate missing-information items are present in the report.", "severity": "error"})
    return issues
