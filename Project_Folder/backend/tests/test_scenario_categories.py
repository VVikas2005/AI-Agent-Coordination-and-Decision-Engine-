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
                "alternatives_considered": [{"name": "Escalate for review", "reason_not_selected": "Slower"}],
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


TEN_DOMAIN_GENERALIZATION_SCENARIOS = [
    ("finance", "A finance team is deciding whether to reduce cash reserves to fund a 120000 unit investment."),
    ("banking", "A bank sees unusual account activity and must decide whether to temporarily restrict transfers."),
    ("healthcare", "A hospital must choose how to reduce emergency-room wait times without compromising patient safety."),
    ("e-commerce", "An e-commerce store has an unresolved checkout failure and customers cannot complete purchases."),
    ("supply_chain", "A supply-chain manager must respond to a two-week delay for a critical component."),
    ("inventory", "Inventory records show a possible 20 percent stock discrepancy across three warehouses."),
    ("manufacturing", "A manufacturing line has recurring defects and must choose a containment and correction strategy."),
    ("marketing", "A marketing team must allocate a fixed campaign budget between two customer segments."),
    ("it_operations", "IT operations has repeated API outages and needs a containment and long-term reliability plan."),
    ("human_resources", "Human resources must redesign hiring for two critical engineering roles within a fixed deadline."),
]


@pytest.mark.parametrize(("domain", "scenario"), TEN_DOMAIN_GENERALIZATION_SCENARIOS)
def test_ten_domain_generalization_pipeline(domain: str, scenario: str) -> None:
    client = CategoryClient(scenario)
    result = asyncio.run(analyze_scenario(scenario, client))

    analysis = next(agent.structured for agent in result.agents if agent.id == "analysis")
    planning = next(agent.structured for agent in result.agents if agent.id == "planning")

    assert len(analysis["options"]) >= 3, domain
    assert analysis["root_causes"], domain
    assert any("Confirmed" in cause or "confirmed" in cause for cause in analysis["root_causes"]), domain
    assert planning["evaluation_criteria"], domain
    assert sum(float(item["weight"]) for item in planning["evaluation_criteria"]) == pytest.approx(1.0), domain
    assert result.report["final_recommendation"], domain
    assert not [issue for issue in result.validation if issue.severity == "error"], domain


FIFTEEN_REQUESTED_SCENARIOS = [
    "A supplier increased component prices by an unspecified amount and the contract renewal is due.",
    "A bank must improve loan application processing time without weakening credit controls.",
    "A hospital needs to reduce appointment wait times while preserving clinical scheduling priorities.",
    "Employee turnover is increasing in a critical team; retention targets and exit-cause data are incomplete.",
    "IT infrastructure downtime is recurring and customers are unable to complete transactions.",
    "Inventory shortages are affecting the highest-selling products with unknown supplier lead times.",
    "Manufacturing defect rates are increasing and the production line may require containment.",
    "A marketing team must allocate a fixed budget across channels whose return is unknown.",
    "A customer support center is considering automation during repeated staffing shortages.",
    "A retailer is deciding whether to expand into a second location with an unknown upfront investment.",
    "A cybersecurity incident is affecting customer accounts and potential unauthorized access is unconfirmed.",
    "A logistics business has delivery delays and the exact delay causes are not yet known.",
    "A small business has a cash-flow gap and must decide whether to defer payments or obtain financing.",
    "Customer dissatisfaction and product returns are rising; the main defect or service cause is unclear.",
    "The technology team must compare upgrading core systems against maintaining the existing platform.",
]


@pytest.mark.parametrize("scenario", FIFTEEN_REQUESTED_SCENARIOS)
def test_fifteen_requested_business_scenarios(scenario: str) -> None:
    client = CategoryClient(scenario)
    result = asyncio.run(analyze_scenario(scenario, client))

    assert len(result.agents) == 5
    assert all(agent.status == "completed" for agent in result.agents)
    analysis = next(agent.structured for agent in result.agents if agent.id == "analysis")
    assert len(analysis["options"]) >= 3
    assert analysis["root_causes"]
    assert result.report["final_recommendation"]
    assert not [issue for issue in result.validation if issue.severity == "error"]

    research = next(agent.structured for agent in result.agents if agent.id == "research")
    assert "known_evidence" in research
    assert "constraints" in research
    assert "evidence_confidence" in research
    assert research["evidence_confidence"] in {"high", "medium", "low"}


@pytest.mark.parametrize(
    ("scenario", "domain"),
    [
        ("Supplier price increased but the replacement cost and contract terms are unknown.", "supply_chain"),
        ("Checkout failures are increasing and the payment gateway root cause is unknown.", "ecommerce"),
        ("Customers are receiving unresolved support responses and product return volumes are rising.", "customer_service"),
        ("The department must cut operating cost without reducing legally required controls.", "budget"),
        ("Employee productivity dropped and exit interview evidence is unavailable.", "workforce"),
        ("A security incident indicates possible unauthorized access but scope is unconfirmed.", "cybersecurity"),
        ("A product launch date may be moved due to uncertain market demand.", "market_entry"),
        ("A legacy system migration may affect uptime and the cutover cost is unknown.", "technology"),
        ("Expansion requires investment, but revenue and approval limits are unknown.", "investment"),
        ("An operational outage affects continuity and the recovery owner is not identified.", "business_continuity"),
        ("Conflicting reports say the same incident was caused by staff or system error.", "conflicting_evidence"),
        ("Urgent action is required, but no financial or technical evidence is available.", "high_uncertainty"),
    ],
)
def test_scenario_independent_structured_decision_fields(scenario: str, domain: str) -> None:
    client = CategoryClient(scenario)
    result = asyncio.run(analyze_scenario(scenario, client))
    analysis = next(agent.structured for agent in result.agents if agent.id == "analysis")
    decision = next(agent.structured for agent in result.agents if agent.id == "decision")

    assert analysis["root_cause_hypotheses"], domain
    assert "financial_analysis" in analysis
    assert isinstance(analysis["success_metrics"], list)
    assert isinstance(analysis["rollback_plan"], list)
    assert isinstance(analysis["reassessment_triggers"], list)
    assert isinstance(decision["success_metrics"], list)
    assert decision["human_review_level"] in {"required", "recommended", "not_required"}
    assert result.report["human_review_level"] in {"required", "recommended", "not_required"}
