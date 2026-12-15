import asyncio

import pytest

from backend.workflow.scenario_analysis import (
    analyze_scenario,
    _mandatory_review_reason,
    _review_assessment,
)


class NoReviewClient:
    model = "test-model"

    async def chat(
        self, *, system_prompt: str, user_prompt: str, num_predict: int
    ) -> str:
        return "NO\nReview reason: None"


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
