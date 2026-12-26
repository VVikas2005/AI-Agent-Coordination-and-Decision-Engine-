"""Deterministic, mocked-LLM regression coverage across scenario categories.

These tests never call a real model. The fake client emits role-appropriate
JSON derived from the scenario text so we verify orchestration, validation,
data flow, governance and evidence propagation rather than model wording.
"""
from __future__ import annotations

import asyncio
import json

import pytest
from pydantic import ValidationError

from backend.api.schemas.scenarios import ScenarioAnalysisRequest
from backend.llm.ollama_client import OllamaUnavailable
from backend.workflow.context import build_scenario_understanding
from backend.workflow.json_utils import as_number, parse_scalar_number
from backend.workflow.scenario_analysis import (
    _mandatory_review_reason,
    analyze_scenario,
)
from backend.workflow.scoring import _extract_cost, normalize_weights
from backend.workflow.validation import validate_analysis

LONG_SCENARIO = (
    "Decision type: Resource allocation. "
    + " ".join(
        f"Known fact {index}: team {index} has {index} available engineers and "
        f"a fixed allocation window of {index} days."
        for index in range(1, 26)
    )
    + " Budget ceiling is 50000 units and the deadline must not move."
)

SCENARIOS = [
    ("finance", "Quarterly operating costs are increasing while revenue is flat; compare ways to restore a sustainable margin."),
    ("banking", "A bank's digital account onboarding completion is below target, and identity checks cannot be weakened."),
    ("healthcare", "A clinic's appointment no-show rate is rising while clinician capacity is fixed; decide how to improve access."),
    ("e_commerce", "Online carts are abandoned before checkout despite stable site traffic; choose a way to improve completed orders."),
    ("supply_chain", "A critical component supplier has uncertain delivery timing; compare continuity strategies without assuming a backup exists."),
    ("inventory", "A retailer has excess stock in some stores and recurring stockouts in others; decide how to rebalance inventory."),
    ("manufacturing", "Assembly throughput is below plan while quality controls must remain in place; compare corrective approaches."),
    ("marketing", "Campaign spend is rising while qualified leads are falling; determine how to improve acquisition efficiency."),
    ("it_operations", "API latency rises during peak periods while the service must remain available; compare operational responses."),
    ("human_resources", "Employee turnover increased across several teams while headcount is capped; identify practical retention options."),
    ("financial_budget_overrun", "A project budget has overrun by 20 percent and a decision is needed."),
    ("hiring_recruitment", "We must hire two engineers within next month with a fixed salary budget."),
    ("product_launch", "The product launch must ship by 2026-02-01; two marketing options are available."),
    ("supplier_delay", "A supplier may miss next month deliveries and we need to decide how to respond."),
    ("customer_escalation", "A customer escalated an unresolved billing dispute and wants a response today."),
    ("technical_incident", "A technical incident caused API errors and the service is degraded."),
    ("cybersecurity", "A security breach was detected and customer data may be exposed."),
    ("business_expansion", "We are evaluating expansion into a second city with a 100000 unit budget."),
    ("resource_allocation", "Allocate five engineers across three internal projects with fixed deadlines."),
    ("deadline_conflict", "Two delivery deadlines conflict and only one team is available."),
    ("operational_failure", "An operational failure stopped order processing in one region."),
    ("investment_cost_benefit", "Compare a 15000 unit investment against a 9000 unit alternative."),
    ("emergency_response", "An emergency response plan is needed for a warehouse safety incident."),
    ("incomplete_scenario", "A vendor offered an unknown price, and the delivery date is not specified."),
    ("ambiguous_scenario", "The team may possibly switch suppliers; the decision owner is unclear."),
    ("conflicting_constraints", "We must cut costs by 30 percent but cannot reduce staff or delay the launch."),
    ("insufficient_information", "We need to choose a vendor; no budget, timeline or shortlist was provided."),
    ("very_large_input", LONG_SCENARIO),
    ("multiple_alternatives", "Choose between rebuild, repair, outsource and defer; all four options are described."),
    ("numerical_calculations", "Budget is 50000 units; option A costs 45000 units and option B costs 60000 units."),
    ("no_feasible_alternative", "Every available option exceeds the mandatory budget cap and violates the deadline."),
    ("routine_support", "A customer asks how to download an invoice; the steps are provided."),
    ("legal_compliance", "An active lawsuit requires a documented compliance decision."),
    ("negated_high_impact", "There is no evidence of fraud in the reviewed account."),
]


class CategoryClient:
    model = "test-model"

    def __init__(self, scenario: str) -> None:
        self.scenario = scenario
        self.calls: list[tuple[str, str, int]] = []

    def _understanding(self) -> dict:
        return build_scenario_understanding(self.scenario)

    async def chat(self, *, system_prompt: str, user_prompt: str, num_predict: int) -> str:
        self.calls.append((system_prompt, user_prompt, num_predict))
        understanding = self._understanding()
        facts = understanding["facts"] or [self.scenario]
        unknowns = understanding["unknowns"]
        constraints = understanding["constraints"]
        missing = [{"item": item, "why_it_matters": "Affects the decision", "how_to_verify": "Confirm with the owner"} for item in unknowns]
        options = [
            {
                "name": "Verify and proceed",
                "description": "Confirm the stated facts, then proceed.",
                "benefits": ["Uses only known information"],
                "disadvantages": ["Requires confirmation"],
                "risks": [{"risk": "Facts change", "likelihood": "low", "impact": "low", "severity": "low", "mitigation": "Verify before acting"}],
                "prerequisites": [],
                "dependencies": [],
                "estimated_cost": "Unknown",
                "cost_basis": "No cost stated in scenario",
                "time_required": "Unknown",
                "feasibility": "Conditional",
                "evidence_used": facts[:2],
                "confidence": "medium",
            },
            {
                "name": "Escalate for review",
                "description": "Ask an accountable owner to decide.",
                "benefits": ["Adds human judgement"],
                "disadvantages": ["Slower"],
                "risks": [{"risk": "Review delay", "likelihood": "low", "impact": "low", "severity": "low", "mitigation": "Set a review deadline"}],
                "prerequisites": [],
                "dependencies": [],
                "estimated_cost": "Unknown",
                "cost_basis": "No cost stated in scenario",
                "time_required": "Unknown",
                "feasibility": "High",
                "evidence_used": facts[:2],
                "confidence": "medium",
            },
            {
                "name": "Combine verification with a staged response",
                "description": "Confirm the critical facts while preparing a reversible action that can be activated if a trigger is met.",
                "benefits": ["Limits delay while preserving the ability to adapt"],
                "disadvantages": ["Requires coordination and an explicit activation trigger"],
                "risks": [{"risk": "Preparation consumes owner capacity", "likelihood": "low", "impact": "low", "severity": "low", "mitigation": "Assign an owner and stop condition"}],
                "prerequisites": ["An accountable owner can confirm the facts"],
                "dependencies": [],
                "estimated_cost": "Unknown",
                "cost_basis": "No cost stated in scenario",
                "time_required": "Unknown",
                "feasibility": "Conditional",
                "evidence_used": facts[:2],
                "confidence": "medium",
            },
        ]

        if system_prompt.startswith("You are the Planning Agent"):
            return json.dumps({
                "objective": understanding["primary_objective"],
                "decision_type": "domain_neutral_decision",
                "explicit_facts": facts,
                "assumptions": [],
                "constraints": constraints,
                "mandatory_constraints": constraints,
                "stakeholders": [],
                "budget_amount": None,
                "evaluation_criteria": [
                    {"name": "Goal fit", "weight": 1, "reason": "Matches the stated objective"},
                    {"name": "Risk", "weight": 1, "reason": "Avoids avoidable harm"},
                ],
                "tasks": [{"task": "Confirm the facts before acting", "owner_agent": "Research Agent"}],
                "missing_information": unknowns,
                "success_criteria": ["A safe, evidence-backed decision"],
            })
        if system_prompt.startswith("You are the Research Agent"):
            return json.dumps({
                "known_evidence": facts,
                "missing_information": missing,
                "research_findings": [],
                "unverified_claims": [],
                "assumptions": [],
                "contradictions": [],
                "sources": [],
                "verification_actions": ["Ask the scenario owner to confirm missing facts"],
                "research_limitations": "Scenario-only; no external research connected.",
            })
        if system_prompt.startswith("You are the Analysis Agent"):
            return json.dumps({
                "options": options,
                "comparison_summary": "Verification uses only stated facts.",
                "cost_benefit_analysis": "No costs were stated in the scenario.",
                "feasibility_analysis": "Feasibility depends on confirmation.",
                "risk_comparison": "Both options carry only low, mitigated risks.",
                "recommended_direction": "Verify and proceed after confirmation.",
                "decision_matrix": {"rows": []},
                "analysis_limitations": [],
            })
        if system_prompt.startswith("You are the Decision Agent"):
            return json.dumps({
                "decision_outcome": "final",
                "selected_option": "Verify and proceed",
                "decision": "Verify and proceed after confirming the stated facts.",
                "reason": "It is grounded only in the provided scenario.",
                "alternatives_considered": [
                    {"name": "Escalate for review", "reason_not_selected": "Slower."},
                    {"name": "Combine verification with a staged response", "reason_not_selected": "Use only if verification identifies a trigger."},
                ],
                "facts_used": facts[:2],
                "assumptions": [],
                "missing_information": unknowns,
                "risks": [],
                "mitigations": [],
                "decision_triggers": ["Escalate if a confirmed fact is false"],
                "next_steps": ["Confirm the stated facts", "Proceed if confirmed"],
                "human_review_required": False,
                "human_review_reason": "None",
                "confidence": "high",
            })
        if system_prompt.startswith("You are the Response Generation Agent"):
            return json.dumps({
                "executive_summary": "Verify the stated facts before acting.",
                "original_objective": understanding["primary_objective"],
                "planning_summary": "Planning structured the scenario.",
                "research_summary": "Research used scenario-only evidence.",
                "evidence_and_sources": ["Scenario only; no external sources connected."],
                "missing_information": unknowns,
                "alternatives_comparison": "Verification is faster than escalation.",
                "decision_matrix_summary": "Both options are feasible after confirmation.",
                "risk_assessment": "Risks are low and mitigated.",
                "final_recommendation": "Verify and proceed after confirming the stated facts.",
                "decision_justification": "Uses only scenario-grounded evidence.",
                "rejected_alternatives": ["Escalate for review: slower"],
                "implementation_roadmap": ["Confirm facts", "Proceed if confirmed"],
                "contingency_plan": ["Escalate if a fact is false"],
                "assumptions_and_limitations": ["Scenario-only evidence"],
                "human_review": "NO",
                "final_conclusion": "Verify and proceed after confirmation.",
                "confidence": "high",
            })
        return "{}"


@pytest.mark.parametrize(("category", "scenario"), SCENARIOS)
def test_category_workflow_is_complete_and_grounded(category: str, scenario: str) -> None:
    client = CategoryClient(scenario)
    understanding = build_scenario_understanding(scenario)

    result = asyncio.run(analyze_scenario(scenario, client))

    assert len(client.calls) == 5, category
    assert [agent.id for agent in result.agents] == [
        "planning", "research", "analysis", "decision", "response"
    ], category
    assert all(agent.status == "completed" for agent in result.agents), category
    assert all(agent.analysis for agent in result.agents), category
    assert not [issue for issue in result.validation if issue.severity == "error"], category
    for section in ("executive_summary", "final_recommendation", "risk_assessment", "assumptions_and_limitations"):
        assert result.report.get(section), f"{category}: missing {section}"
    assert result.report["root_cause_analysis"], category
    assert any(
        cause.casefold().startswith(("possible", "unconfirmed", "unknown"))
        for cause in result.report["root_cause_analysis"]
    ), category
    assert "Verify and proceed" in result.report["final_recommendation"], category
    for fact in understanding["facts"][:2]:
        assert fact in result.evidence.facts, f"{category}: fact lost: {fact}"
    for constraint in understanding["constraints"][:2]:
        assert constraint in result.evidence.constraints, f"{category}: constraint lost: {constraint}"
    for unknown in understanding["unknowns"][:2]:
        assert unknown in result.evidence.missing, f"{category}: missing info lost: {unknown}"
    assert result.evidence.items, f"{category}: evidence provenance items missing"

    expected_review = bool(understanding["unknowns"]) or bool(_mandatory_review_reason(scenario))
    assert result.requires_approval is expected_review, category
    if expected_review:
        assert result.approval_reason, category
    if result.requires_approval and not _mandatory_review_reason(scenario):
        # Missing information must never leave high confidence.
        assert result.confidence_assessment.evidence_confidence == "low", category


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12000", 12000.0),
        ("₹1,20,000", 120000.0),
        ("USD 2.5 million", 2_500_000.0),
        ("45 crore", 450_000_000.0),
        ("2026-02-01", None),
        ("10%", None),
        ("1-2 days", None),
        ("between 5 and 10", None),
        ("-500", None),
        (True, None),
        (float("nan"), None),
    ],
)
def test_strict_number_parser(text, expected) -> None:
    assert parse_scalar_number(text) == expected


def test_cost_extraction_uses_the_same_strict_parser() -> None:
    assert _extract_cost({"estimated_cost_amount": "₹45,000"}) == 45000.0
    assert _extract_cost({"estimated_cost": "1-2 days"}) is None
    assert _extract_cost({"cost": "10%"}) is None
    assert as_number("deadline 2026-02-01") is None


def test_weights_drop_invalid_values_and_sum_to_one() -> None:
    weights = normalize_weights([
        {"name": "A", "weight": -1},
        {"name": "B", "weight": 30},
        {"name": "C", "weight": 70},
    ])
    assert [item["name"] for item in weights] == ["B", "C"]
    assert round(sum(item["weight"] for item in weights), 4) == 1.0


def test_budget_validation_flags_infeasible_option() -> None:
    issues = validate_analysis(
        {
            "options": [
                {"name": "A", "cost_amount": 60000, "cost_basis": "Quote", "feasibility": "High", "risks": [{"risk": "R"}]},
                {"name": "B", "cost_amount": 10000, "cost_basis": "Quote", "feasibility": "High", "risks": [{"risk": "R"}]},
            ],
            "decision_matrix": {"rows": []},
        },
        {"budget_amount": 50000},
    )
    assert any(issue["field"] == "budget" for issue in issues)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, False), ("x", False), ("  ", False), ("ab", False), ("abc", True)],
)
def test_scenario_request_validation(value, expected) -> None:
    if expected:
        assert ScenarioAnalysisRequest(scenario="  " + value + "  ").scenario == value
    else:
        with pytest.raises(ValidationError):
            ScenarioAnalysisRequest(scenario=value)


def test_ollama_infrastructure_error_is_not_swallowed() -> None:
    class UnavailableClient:
        model = "test-model"

        async def chat(self, **kwargs):
            raise OllamaUnavailable("service down")

    with pytest.raises(OllamaUnavailable):
        asyncio.run(analyze_scenario("A supplier is late.", UnavailableClient()))
