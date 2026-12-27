from backend.security import hash_password, token_digest, verify_password
from backend.api.routes.scenarios import _scenario_response
from backend.quality import summarize_reviews
from backend.workflow.scenario_analysis import _review_assessment
from backend.api.schemas.auth import LoginRequest
from db.repository.scenario_runs import _sanitize_run_for_user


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


def test_login_request_enforces_matching_account_type() -> None:
    user_login = LoginRequest(
        username="Vikas",
        password="password",
        account_type="user",
    )
    admin_login = LoginRequest(
        username="Admin",
        password="password",
        account_type="admin",
    )

    assert user_login.account_type == "user"
    assert admin_login.account_type == "admin"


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


def test_manual_recommendation_hides_ai_report_from_user() -> None:
    response = _scenario_response(
        {
            "_id": "review-id",
            "status": "approved",
            "scenario": "A decision.",
            "model": "test-model",
            "final_recommendation": "Manual recommendation.",
            "agents": [{"id": "planning", "name": "Planning", "focus": "Focus", "analysis": "Draft"}],
            "report": {"final_recommendation": "AI draft recommendation"},
            "approval_reason": "High impact.",
            "review_action": "manual",
        }
    )

    assert response.recommendation == "Manual recommendation."
    assert response.agents == []
    assert response.report == {}


def test_pending_run_masks_draft_recommendation_and_agents() -> None:
    sanitized = _sanitize_run_for_user(
        {
            "run_id": "RUN-123",
            "review_id": "507f1f77bcf86cd799439011",
            "review_status": "pending_review",
            "recommendation": "Secret unapproved AI draft",
            "agents": [{"id": "planning", "name": "Planning", "focus": "Focus", "analysis": "Draft"}],
            "report": {"final_recommendation": "Secret unapproved AI draft"},
            "approval_reason": "Needs review",
        }
    )

    assert sanitized["status"] == "pending_review"
    assert sanitized["id"] == "507f1f77bcf86cd799439011"
    assert "Secret unapproved" not in sanitized["recommendation"]
    assert sanitized["agents"] == []
    assert sanitized["report"] == {}


def test_quality_summary_counts_manual_override_without_reason() -> None:
    summary = summarize_reviews(
        [
            {"status": "approved", "review_action": "manual", "approval_reason": None},
            {"status": "approved", "review_action": "approve_ai", "approval_reason": "Uncertain"},
            {"status": "approved", "approval_reason": None},
        ]
    )

    assert summary["direct_approved"] == 1
    assert summary["published"] == 2
    assert summary["manual_published"] == 1
    assert summary["ai_approved"] == 1
    assert summary["review_required"] == 2
