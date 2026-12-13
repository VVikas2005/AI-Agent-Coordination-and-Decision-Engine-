from backend.security import hash_password, token_digest, verify_password
from backend.api.routes.scenarios import _scenario_response
from backend.workflow.scenario_analysis import _review_assessment


def test_password_hash_is_salted_and_verifies_without_storing_plaintext() -> None:
    first_hash = hash_password("correct horse battery")
    second_hash = hash_password("correct horse battery")

    assert first_hash != second_hash
    assert "correct horse battery" not in first_hash
    assert verify_password("correct horse battery", first_hash)
    assert not verify_password("wrong password", first_hash)


def test_session_token_digest_is_deterministic() -> None:
    assert token_digest("session-token") == token_digest("session-token")
    assert token_digest("session-token") != token_digest("another-token")


def test_review_assessment_escalates_unclear_output() -> None:
    required, reason = _review_assessment("Decision: Check the facts first.")

    assert required
    assert reason


def test_review_assessment_respects_explicit_no() -> None:
    required, reason = _review_assessment(
        "Human review: NO\nReview reason: None"
    )

    assert not required
    assert reason is None


def test_review_assessment_returns_model_reason_for_yes() -> None:
    required, reason = _review_assessment(
        "Human review: YES\nReview reason: Critical costs are unknown."
    )

    assert required
    assert reason == "Critical costs are unknown."


def test_review_assessment_reads_markdown_and_placeholder_drift() -> None:
    required, reason = _review_assessment(
        "**Human review (YES or NO):** YES\n"
        "**Review reason (one sentence or None):** Costs are unconfirmed."
    )

    assert required
    assert reason == "Costs are unconfirmed."


def test_review_assessment_reads_bold_line_without_reason() -> None:
    required, reason = _review_assessment("**Human review:** YES.")

    assert required
    assert reason == (
        "The AI flagged uncertainty or potentially high-impact consequences."
    )


def test_review_assessment_reads_dash_separator_and_lowercase() -> None:
    required, reason = _review_assessment("Human review - no")

    assert not required
    assert reason is None


def test_manual_recommendation_hides_agent_outputs_from_user() -> None:
    response = _scenario_response(
        {
            "_id": "review-id",
            "status": "approved",
            "scenario": "A decision.",
            "model": "test-model",
            "final_recommendation": "Manual recommendation.",
            "agents": [
                {
                    "id": "planning",
                    "name": "Planning",
                    "focus": "Focus",
                    "analysis": "Draft",
                }
            ],
            "approval_reason": "High impact.",
            "review_action": "manual",
        }
    )

    assert response.recommendation == "Manual recommendation."
    assert response.agents == []


def test_admin_approved_ai_recommendation_keeps_agent_outputs() -> None:
    agent = {
        "id": "planning",
        "name": "Planning Agent",
        "focus": "Planning",
        "analysis": "Verified output.",
    }
    response = _scenario_response(
        {
            "_id": "review-id",
            "status": "approved",
            "scenario": "A decision.",
            "model": "test-model",
            "final_recommendation": "AI recommendation.",
            "agents": [agent],
            "approval_reason": "High impact.",
            "review_action": "approve_ai",
        }
    )

    assert response.recommendation == "AI recommendation."
    assert [item.analysis for item in response.agents] == ["Verified output."]
