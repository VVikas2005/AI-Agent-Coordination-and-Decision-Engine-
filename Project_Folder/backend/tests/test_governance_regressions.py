import asyncio
from types import SimpleNamespace

import pytest
from bson import ObjectId
from fastapi import HTTPException
from pydantic import ValidationError

from backend.api.routes import admin as admin_routes
from backend.api.routes import scenarios as scenario_routes
from backend.api.schemas.scenarios import (
    ReviewActionRequest,
    ScenarioAnalysisRequest,
)
from backend.workflow.scenario_analysis import _normalize_report
from backend.workflow.validation import validate_decision, validate_report
from db.mongo import StorageError
from db.repository.scenario_runs import _sanitize_run_for_user


def _async_identity(func, *args, **kwargs):
    async def run():
        return func(*args, **kwargs)

    return run()


def test_concrete_mitigation_without_keyword_is_accepted() -> None:
    options = [
        {
            "name": "Confirm Supplier ETA",
            "risks": [
                {
                    "risk": "Supplier may not confirm",
                    "severity": "high",
                    "mitigation": "Contact multiple suppliers or use alternative suppliers",
                }
            ],
        }
    ]
    decision = {"selected_option": "Confirm Supplier ETA"}

    issues = validate_decision(decision, {}, {"options": options})

    assert not [issue for issue in issues if issue["field"] == "risk_consistency"]


def test_report_paraphrase_of_decision_text_is_accepted() -> None:
    decision = {
        "selected_option": "Option 1: Confirm Supplier ETA",
        "decision": "Ensure timely delivery by confirming the supplier's expected delivery date.",
    }
    report = {
        "final_recommendation": (
            "Ensure timely delivery by confirming the supplier's expected delivery date."
        )
    }

    issues = validate_report(report, decision)

    assert not [issue for issue in issues if issue["field"] == "final_recommendation"]


def test_none_human_review_is_replaced_with_readable_status() -> None:
    normalized = _normalize_report(
        {"human_review": "None", "final_recommendation": "Proceed after verification."},
        {
            "selected_option": "Proceed after verification",
            "decision": "Proceed after verification.",
            "human_review_required": False,
            "human_review_reason": "None",
        },
        {"objective": "Resolve the request."},
    )

    assert normalized["human_review"].startswith("NO -")


def test_pending_scenario_response_hides_ai_derived_fields() -> None:
    response = scenario_routes._scenario_response(
        {
            "_id": "507f1f77bcf86cd799439011",
            "status": "pending_review",
            "scenario": "A supplier is late.",
            "model": "test-model",
            "final_recommendation": None,
            "agents": [{"id": "planning", "analysis": "Draft"}],
            "report": {"final_recommendation": "Secret draft"},
            "evidence": {"facts": ["Secret fact"]},
            "validation": [{"issue": "Secret validation", "severity": "error"}],
            "agent_statuses": [{"id": "planning", "status": "completed"}],
            "confidence_assessment": {"evidence_confidence": "high"},
            "decision_outcome": "final",
            "confidence": "high",
        }
    )

    assert response.recommendation is None
    assert response.agents == []
    assert response.report == {}
    assert response.evidence.facts == []
    assert response.evidence.items == []
    assert response.validation == []
    assert response.agent_statuses == []
    assert response.confidence_assessment.evidence_confidence == "low"
    assert response.decision_outcome == "pending_review"
    assert response.confidence == "pending_review"


def test_pending_run_sanitizer_hides_ai_derived_fields() -> None:
    sanitized = _sanitize_run_for_user(
        {
            "run_id": "RUN-1",
            "review_status": "pending_review",
            "recommendation": "Secret unapproved AI draft",
            "agents": [{"id": "planning", "analysis": "Draft"}],
            "report": {"final_recommendation": "Secret unapproved AI draft"},
            "evidence": {"items": [{"claim": "Secret fact"}]},
            "validation": [{"issue": "Secret validation"}],
            "agent_statuses": [{"id": "decision", "status": "completed"}],
            "confidence_assessment": {"direction_confidence": "high"},
            "decision_outcome": "final",
            "confidence": "high",
        }
    )

    assert sanitized["evidence"] == {}
    assert sanitized["validation"] == []
    assert sanitized["agent_statuses"] == []
    assert sanitized["confidence_assessment"] == {}
    assert sanitized["decision_outcome"] == "pending_review"
    assert sanitized["confidence"] == "pending_review"


def test_request_id_is_validated() -> None:
    request = ScenarioAnalysisRequest(
        scenario="A supplier is late.", request_id="  client-123  "
    )
    assert request.request_id == "client-123"

    with pytest.raises(ValidationError):
        ScenarioAnalysisRequest(scenario="A supplier is late.", request_id="bad id!")


def test_repeated_request_id_returns_existing_submission(monkeypatch) -> None:
    existing = {
        "_id": "507f1f77bcf86cd799439011",
        "user_id": "user-1",
        "status": "approved",
        "scenario": "A supplier is late.",
        "model": "test-model",
        "final_recommendation": "Confirm the supplier ETA.",
        "agents": [],
        "run_id": "RUN-EXISTING",
        "review_action": "approve_ai",
    }
    seen_queries = []

    def find_one(query):
        seen_queries.append(query)
        return existing if query.get("request_id") == "client-123" else None

    database = {"scenario_reviews": SimpleNamespace(find_one=find_one)}
    monkeypatch.setattr(scenario_routes, "run_in_threadpool", _async_identity)

    async def fail_analysis(*args, **kwargs):
        raise AssertionError("Agents must not run for a repeated request_id")

    monkeypatch.setattr(scenario_routes, "analyze_scenario", fail_analysis)

    response = asyncio.run(
        scenario_routes.analyze_scenario_route(
            ScenarioAnalysisRequest(
                scenario="A supplier is late.", request_id="client-123"
            ),
            database=database,
            user={"id": "user-1", "username": "user"},
        )
    )

    assert response.run_id == "RUN-EXISTING"
    assert seen_queries == [{"user_id": "user-1", "request_id": "client-123"}]


def test_publish_review_surfaces_run_history_failure(monkeypatch) -> None:
    review = {
        "_id": ObjectId("507f1f77bcf86cd799439011"),
        "status": "pending_review",
        "scenario": "A supplier is late.",
        "model": "test-model",
        "draft_recommendation": "Confirm the supplier ETA.",
        "run_id": "RUN-1",
    }
    database = {
        "scenario_reviews": SimpleNamespace(
            find_one=lambda query: review,
            find_one_and_update=lambda *args, **kwargs: pytest.fail(
                "Review must not be published when run history fails"
            ),
        )
    }

    def fail_publish(*args, **kwargs):
        raise StorageError("MongoDB is down")

    monkeypatch.setattr(admin_routes.scenario_runs, "publish_run_review", fail_publish)

    with pytest.raises(HTTPException) as error:
        admin_routes.publish_review(
            "507f1f77bcf86cd799439011",
            ReviewActionRequest(action="approve_ai"),
            database=database,
            admin={"id": "admin-1", "username": "Admin"},
        )

    assert error.value.status_code == 503
