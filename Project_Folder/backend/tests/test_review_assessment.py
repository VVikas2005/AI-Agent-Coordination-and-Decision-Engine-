import asyncio

import pytest

from backend.workflow.scenario_analysis import (
    analyze_scenario,
    _mandatory_review_reason,
    _review_assessment,
)


class NoReviewClient:
    """Role-aware client: all agents return valid JSON, decision says NO review.

    The earlier version returned "NO" for every agent, which made planning,
    analysis and response fail validation. Those unrelated errors forced review
    and made the policy test meaningless.
    """

    model = "test-model"

    async def chat(
        self, *, system_prompt: str, user_prompt: str, num_predict: int
    ) -> str:
        if "Planning Agent" in system_prompt:
            return (
                '{"objective":"Resolve the customer request.",'
                '"decision_type":"customer_support",'
                '"explicit_facts":["The customer described a request."],'
                '"assumptions":[],"constraints":[],"mandatory_constraints":[],'
                '"stakeholders":["Customer"],"budget_amount":null,'
                '"evaluation_criteria":[{"name":"Safety","weight":1,"reason":"Protect the customer"}],'
                '"tasks":[{"task":"Review request","owner_agent":"Research Agent"}],'
                '"missing_information":[],"success_criteria":["Clear next step"]}'
            )
        if "Research Agent" in system_prompt:
            return (
                '{"known_evidence":["The customer described a request."],'
                '"missing_information":[],"research_findings":[],'
                '"unverified_claims":[],"assumptions":[],"contradictions":[],'
                '"sources":[],"verification_actions":[],'
                '"research_limitations":"Scenario-only; no external research connected."}'
            )
        if "Analysis Agent" in system_prompt:
            return (
                '{"options":['
                '{"name":"Provide documented steps","description":"Share the known steps.",'
                '"benefits":["Quick"],"disadvantages":["Limited detail"],'
                '"risks":[{"risk":"Steps may be incomplete","likelihood":"low",'
                '"impact":"low","severity":"low","mitigation":"Verify against account state"}],'
                '"prerequisites":[],"dependencies":[],"estimated_cost":"Unknown",'
                '"cost_basis":"No cost stated","time_required":"Minutes",'
                '"feasibility":"High","evidence_used":["Scenario"],"confidence":"medium"},'
                '{"name":"Escalate for manual help","description":"Ask an agent to assist.",'
                '"benefits":["More thorough"],"disadvantages":["Slower"],'
                '"risks":[{"risk":"Extra handling time","likelihood":"low",'
                '"impact":"low","severity":"low","mitigation":"Set a response window"}],'
                '"prerequisites":[],"dependencies":[],"estimated_cost":"Unknown",'
                '"cost_basis":"No cost stated","time_required":"Hours",'
                '"feasibility":"High","evidence_used":["Scenario"],"confidence":"medium"}'
                '],"comparison_summary":"Documented steps are faster.",'
                '"cost_benefit_analysis":"No costs stated.",'
                '"feasibility_analysis":"Both options are feasible.",'
                '"risk_comparison":"Risks are low.",'
                '"recommended_direction":"Provide documented steps.",'
                '"decision_matrix":{"rows":[]},"analysis_limitations":[]}'
            )
        if "Decision Agent" in system_prompt:
            return (
                '{"decision_outcome":"final","selected_option":"Provide documented steps",'
                '"decision":"Provide documented steps.",'
                '"reason":"The request is routine and low-risk.",'
                '"alternatives_considered":[{"name":"Escalate for manual help",'
                '"reason_not_selected":"Slower than needed."}],'
                '"facts_used":[],"assumptions":[],"missing_information":[],'
                '"risks":[],"mitigations":[],"decision_triggers":[],"next_steps":["Share the invoice instructions in the authenticated support reply."],'
                '"human_review_required":false,"human_review_reason":"None",'
                '"confidence":"medium"}'
            )
        if "Response Generation Agent" in system_prompt:
            return (
                '{"executive_summary":"Provide the documented steps.",'
                '"original_objective":"Resolve the customer request.",'
                '"planning_summary":"Request was framed.",'
                '"research_summary":"Scenario-only evidence.",'
                '"evidence_and_sources":["Scenario only."],"missing_information":[],'
                '"alternatives_comparison":"Steps are faster than escalation.",'
                '"decision_matrix_summary":"Both options are feasible.",'
                '"risk_assessment":"Low risk.",'
                '"final_recommendation":"Provide documented steps.",'
                '"decision_justification":"Routine request.",'
                '"rejected_alternatives":["Escalate for manual help: slower."],'
                '"implementation_roadmap":["Share the steps."],"contingency_plan":[],'
                '"assumptions_and_limitations":["Scenario-only."],'
                '"human_review":"NO","final_conclusion":"Provide documented steps.",'
                '"confidence":"medium"}'
            )
        return "{}"


@pytest.mark.parametrize(
    "decision",
    [
        "Human review: NO\nReview reason: None",
        "NO",
        "NO\nReview reason: None",
        "Human review: YES\nReview reason: The request is routine and low-risk.",
        (
            "Human review: YES\nReview reason: The request is clear, no facts "
            "are missing, and there are no high-risk actions."
        ),
        (
            "Human review: YES\nReview reason: RISK: The customer's inquiry "
            "involves an ongoing order, and tracking steps are provided, which "
            "indicates a potential change in the status of the order. The "
            "scenario does not mention any immediate safety, financial, or "
            "legal issues that necessitate a human review. However, the inquiry "
            "suggests a change in the status of the order. A brief human review "
            "is appropriate to confirm the steps and ensure clarity."
        ),
    ],
)
def test_routine_or_explicitly_low_risk_decisions_do_not_require_review(
    decision: str,
) -> None:
    assert _review_assessment(decision) == (False, None)


@pytest.mark.parametrize(
    "decision",
    [
        "Human review: YES\nReview reason: RISK: Suspected fraud.",
        "Human review: YES\nReview reason: RISK: Battery is swelling and hot, creating a fire hazard.",
        "Human review: YES\nReview reason: AMBIGUITY: Critical facts conflict.",
        "Human review: YES\nReview reason: The facts are contradictory.",
    ],
)
def test_material_risk_or_ambiguity_requires_review(decision: str) -> None:
    requires_review, reason = _review_assessment(decision)

    assert requires_review
    assert reason


def test_missing_assessment_requires_review() -> None:
    assert _review_assessment("No review assessment was provided.")[0]


def test_explicit_no_review_text_is_respected_without_the_marker() -> None:
    decision = (
        "Review reason: None\n\n"
        "The scenario is routine. No additional review is necessary."
    )

    assert _review_assessment(decision) == (False, None)


@pytest.mark.parametrize(
    "scenario",
    [
        "The customer reports a battery swelling and getting hot.",
        "The customer reports a fraudulent transaction on their account.",
        "The customer is asking about an active lawsuit.",
        "The customer requests a large refund outside the policy limit.",
    ],
)
def test_explicit_high_impact_scenarios_require_review(scenario: str) -> None:
    assert _mandatory_review_reason(scenario)


def test_negated_risk_and_routine_support_do_not_trigger_mandatory_review() -> None:
    assert _mandatory_review_reason(
        "There is no evidence of a fraudulent transaction."
    ) is None
    assert _mandatory_review_reason(
        "A customer asks where to download their invoice."
    ) is None


@pytest.mark.parametrize(
    ("scenario", "expected_review"),
    [
        ("A customer asks how to download an invoice; the steps are provided.", False),
        ("A customer reports their battery is swelling and hot.", True),
    ],
)
def test_scenario_workflow_applies_review_policy(
    scenario: str, expected_review: bool
) -> None:
    result = asyncio.run(analyze_scenario(scenario, NoReviewClient()))

    assert result.requires_approval is expected_review
