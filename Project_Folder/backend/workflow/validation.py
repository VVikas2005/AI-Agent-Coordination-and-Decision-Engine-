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


_UNCERTAIN_CLAIM_CUE = re.compile(
    r"\b(?:might|could|possibly|perhaps|likely|unclear|unknown|not (?:yet )?confirmed|"
    r"unconfirmed|pending|tbd|to be confirmed|no confirmation|assum(?:e|ed|ption)|"
    r"suspect(?:ed)?|rumo[u]?r|projected|estimated|expected to|approx(?:imately)?|"
    r"may\s+(?:miss|delay|slip|be|not|require|cause|lead|result|happen|occur|affect|"
    r"increase|exceed|provide|arrive|ship|deliver|need|have|take|cost|change|"
    r"impact|also|cannot))\b",
    re.IGNORECASE,
)
_CONCRETE_FACT_TOKEN = re.compile(
    r"(?:\b\d{4}-\d{1,2}-\d{1,2}\b|"
    r"(?:[$₹€£]\s*\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s*(?:percent|%|k|million|lakh|crore)\b)|"
    r"\b\d+\s*-?\s*(?:week|month|day|hour|year)s?\b)",
    re.IGNORECASE,
)


def _research_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 3}


def validate_research(
    research: dict[str, Any],
    scenario: str | None = None,
    understanding: dict[str, Any] | None = None,
    planning: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    del planning  # Reserved for future cross-stage checks.

    known = as_list(research.get("known_evidence") or research.get("facts"))
    missing = [m for m in (research.get("missing_information") or []) if isinstance(m, dict)]
    actions = [a for a in (research.get("verification_actions") or []) if isinstance(a, dict)]
    sources = [s for s in (research.get("sources") or []) if isinstance(s, dict)]
    findings = [f for f in (research.get("research_findings") or []) if isinstance(f, dict)]

    # Must separate known vs missing/assumptions
    if not known:
        issues.append({"agent": "research", "field": "known_evidence", "issue": "No known evidence/facts were listed.", "severity": "warning"})
    if not missing and not as_list(research.get("unknowns")):
        issues.append({"agent": "research", "field": "missing_information", "issue": "Missing information was not identified.", "severity": "warning"})

    # Preserve explicit scenario facts (especially dates, amounts and constraints).
    known_blob = "\n".join(known).casefold()
    scenario_statements = [
        as_text(item.get("claim")) if isinstance(item, dict) else as_text(item)
        for item in ((understanding or {}).get("evidence_items") or [])
    ]
    scenario_statements = [
        s for s in scenario_statements
        if s and as_text((understanding or {}).get("original_input") or "") and s.casefold() in (understanding or {}).get("original_input", "").casefold()
    ]
    lost = [s for s in scenario_statements if s.casefold() not in known_blob]
    if lost:
        issues.append({
            "agent": "research",
            "field": "known_evidence",
            "issue": f"Original scenario facts were not preserved in known_evidence: {'; '.join(lost[:3])}",
            "severity": "warning",
        })
    concrete_tokens = set(_CONCRETE_FACT_TOKEN.findall(scenario or ""))
    missing_tokens = sorted(t for t in concrete_tokens if t.casefold() not in known_blob)
    if missing_tokens:
        issues.append({
            "agent": "research",
            "field": "known_evidence",
            "issue": f"Concrete dates, amounts or quantities from the scenario are missing from known_evidence: {', '.join(missing_tokens[:5])}",
            "severity": "warning",
        })

    # Never classify assumptions or unverified claims as confirmed evidence.
    uncertain_known = [item for item in known if _UNCERTAIN_CLAIM_CUE.search(item)]
    if uncertain_known:
        issues.append({
            "agent": "research",
            "field": "known_evidence",
            "issue": f"Potentially unverified claims must not be listed as known evidence: {'; '.join(uncertain_known[:2])}",
            "severity": "warning",
        })

    # Every critical/high missing item must have a practical verification action.
    action_words = [_research_words(" ".join(as_text(a.get(k)) for k in ("what_to_verify", "how_to_verify"))) for a in actions]
    uncovered = []
    for entry in missing:
        priority = as_text(entry.get("priority"), "medium").lower()
        if priority not in {"critical", "high"}:
            continue
        words = _research_words(as_text(entry.get("item")))
        if not any(words & aw for aw in action_words):
            uncovered.append(as_text(entry.get("item")))
    if uncovered:
        issues.append({
            "agent": "research",
            "field": "verification_actions",
            "issue": f"Critical/high missing information lacks verification actions: {'; '.join(uncovered[:3])}",
            "severity": "warning",
        })

    required_action_fields = ("what_to_verify", "how_to_verify", "owner", "expected_outcome")
    incomplete_actions = [
        as_text(a.get("what_to_verify"), "unnamed")
        for a in actions
        if any(not as_text(a.get(field)) for field in required_action_fields)
    ]
    if incomplete_actions:
        issues.append({
            "agent": "research",
            "field": "verification_actions",
            "issue": f"Verification actions must state what, how, owner and expected outcome: {'; '.join(incomplete_actions[:3])}",
            "severity": "warning",
        })

    incomplete_missing = [
        as_text(m.get("item"), "unnamed")
        for m in missing
        if any(not as_text(m.get(field)) for field in ("why_it_matters", "how_to_verify", "owner", "priority"))
    ]
    if incomplete_missing:
        issues.append({
            "agent": "research",
            "field": "missing_information",
            "issue": f"Missing information items must state why it matters, how to verify, owner and priority: {'; '.join(incomplete_missing[:3])}",
            "severity": "warning",
        })

    # No fabricated external research or citations.
    text = str(research).lower()
    external_claim_cues = (
        "i searched", "i browsed", "i found online", "according to website",
        "according to report", "live search", "web search results",
        "external research was performed", "external sources retrieved",
        "https://", "www.",
    )
    external_sources = [
        s for s in sources
        if "external" in as_text(s.get("origin")).lower()
        or _contains_any(f"{as_text(s.get('name'))} {as_text(s.get('reference'))}", ["https://", "www."])
    ]
    if _contains_any(text, list(external_claim_cues)) and not external_sources:
        issues.append({
            "agent": "research",
            "field": "sources",
            "issue": "Research claims external lookup but no external source was retrieved; mark as unverified or state that external research was not performed.",
            "severity": "error",
        })
    for finding in findings:
        if finding.get("status") in {"NOT_PERFORMED", "HISTORICAL_CONTEXT"}:
            continue
        if _contains_any(str(finding), ["https://", "www.", "according to report", "web search"]) and not external_sources:
            issues.append({
                "agent": "research",
                "field": "research_findings",
                "issue": "Research finding cites an external source that was not retrieved.",
                "severity": "error",
            })
            break

    if not as_text(research.get("research_limitations")) and not external_sources:
        issues.append({
            "agent": "research",
            "field": "research_limitations",
            "issue": "State explicitly that external research was not performed.",
            "severity": "warning",
        })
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
    return issues
