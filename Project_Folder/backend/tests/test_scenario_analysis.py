import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from backend.agents.roles import AGENT_ROLES
from backend.api.schemas.scenarios import ScenarioAnalysisRequest
from backend.llm.ollama_client import OllamaClient, OllamaOutputLimitError
from backend.workflow.context import build_scenario_understanding
from backend.workflow.json_utils import extract_json_object
from backend.workflow.scenario_analysis import (
    _call_json,
    _missing_information_requires_review,
    _normalize_decision,
    _normalize_research,
    _normalize_report,
    _review_assessment,
    analyze_scenario,
)
from backend.workflow.validation import (
    validate_analysis,
    validate_decision,
    validate_report,
)


class FakeChatClient:
    model = "test-model"

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, int]] = []

    async def chat(self, *, system_prompt: str, user_prompt: str, num_predict: int) -> str:
        self.calls.append((system_prompt, user_prompt, num_predict))
        if "Planning Agent" in system_prompt:
            return '{"objective":"Handle the supplier delay.","decision_type":"supplier_risk_mitigation","explicit_facts":["Supplier may miss next month deliveries."],"assumptions":[],"constraints":["No confirmed backup supplier"],"stakeholders":["Operations"],"budget_amount":null,"budget_currency":null,"deadline":"next month","evaluation_criteria":[{"name":"Continuity","weight":0.5,"reason":"keep supply"},{"name":"Risk","weight":0.5,"reason":"avoid disruption"}],"tasks":[{"task":"Confirm ETA","owner_agent":"Research Agent","priority":"high","depends_on":[],"success_signal":"ETA confirmed"}],"missing_information":["Current ETA"],"risks":["Stockout"],"success_criteria":["Supply continuity"],"execution_plan":["Confirm facts","Compare options"]}'
        if "Research Agent" in system_prompt:
            return '{"known_evidence":["Supplier may miss next month deliveries."],"missing_information":[{"item":"Confirmed ETA","why_it_matters":"Changes urgency","how_to_verify":"Ask supplier","owner":"Procurement"}],"research_findings":[],"unverified_claims":[],"assumptions":[],"contradictions":[],"sources":[],"verification_actions":["Email supplier for ETA"],"research_limitations":"No external web search connected; scenario-only."}'
        if "Analysis Agent" in system_prompt:
            return '{"options":[{"name":"Confirm ETA and stock","description":"Verify facts first","benefits":["Low risk"],"disadvantages":["Takes time"],"risks":[{"risk":"Delay persists","likelihood":"medium","impact":"medium","severity":"medium","mitigation":"Prepare backup"}],"prerequisites":[],"dependencies":[],"estimated_cost":"Unknown","cost_basis":"No cost stated","time_required":"1-2 days","feasibility":"High","evidence_used":["Scenario"],"confidence":"high"},{"name":"Switch supplier now","description":"Use alternate supplier","benefits":["Faster if available"],"disadvantages":["Unknown cost/availability"],"risks":[{"risk":"Higher cost","likelihood":"medium","impact":"high","severity":"high","mitigation":"Get quote first"}],"prerequisites":["Alternate supplier available"],"dependencies":[],"estimated_cost":"Unknown","cost_basis":"No quote","time_required":"Unknown","feasibility":"Conditional","evidence_used":["Scenario"],"confidence":"low"}],"comparison_summary":"Verifying facts is safer first.","cost_benefit_analysis":"No costs known.","feasibility_analysis":"Switch is conditional.","risk_comparison":"Switch has higher unknown risk.","recommended_direction":"Verify first.","analysis_limitations":["Costs unknown"]}'
        if "Decision Agent" in system_prompt:
            return '{"decision_outcome":"conditional","selected_option":"Confirm ETA and stock","decision":"Confirm supplier ETA and current stock before committing to a backup supplier.","reason":"Key facts are missing.","alternatives_considered":[{"name":"Switch supplier now","reason_not_selected":"Availability and cost are unknown."}],"facts_used":["Supplier may miss next month deliveries."],"assumptions":["A short delay is possible."],"missing_information":["Confirmed ETA","Current stock"],"risks":["Stockout if delay is long"],"mitigations":["Prepare backup quote"],"decision_triggers":["If ETA slips beyond next month, request backup quote."],"next_steps":["Contact supplier for confirmed ETA.","Check stock against demand."],"contingency_plan":["If shortage confirmed, request backup supplier quote."],"human_review_required":true,"human_review_reason":"Critical ETA and stock information is missing.","confidence":"medium","estimated_cost_amount":null,"budget_feasible":null,"deadline_feasible":null}'
        if "Response Generation Agent" in system_prompt:
            return '{"executive_summary":"Verify supplier ETA and stock before spending.","original_objective":"Handle the supplier delay.","planning_summary":"Planning framed the decision and missing facts.","research_summary":"Research identified missing ETA/stock evidence.","evidence_and_sources":["Scenario only; no external sources connected."],"missing_information":["Confirmed ETA","Current stock"],"alternatives_comparison":"Verifying facts first is lower risk than switching immediately.","decision_matrix_summary":"Verification option scored highest on feasibility/risk.","risk_assessment":"Switching now has unknown cost/availability risk.","final_recommendation":"Confirm supplier ETA and current stock before committing to a backup supplier.","decision_justification":"Critical facts are missing.","rejected_alternatives":["Switch supplier now: cost and availability unknown."],"implementation_roadmap":["Contact supplier for ETA.","Check stock against demand."],"contingency_plan":["If shortage confirmed, request backup quote."],"assumptions_and_limitations":["No external research was performed.","Cost unknown."],"human_review":"YES - Critical ETA and stock information is missing.","final_conclusion":"Verify first, then act on confirmed shortage.","confidence":"medium"}'
        return "{}"


def test_research_and_analysis_prompts_require_evidence_grounding() -> None:
    roles = {role.id: role for role in AGENT_ROLES}
    research_prompt = roles["research"].system_prompt
    analysis_prompt = roles["analysis"].system_prompt

    assert "Do not infer" in research_prompt or "Never turn" in research_prompt
    assert "Never fabricate" in research_prompt
    assert "Do not convert assumptions or unknowns into facts" in analysis_prompt
    assert "zero unsupported numbers" in analysis_prompt
    assert "generic alternatives" in analysis_prompt


def test_scenario_coordinates_agents_and_passes_context() -> None:
    client = FakeChatClient()
    scenario = "A supplier may miss next month's deliveries."

    result = asyncio.run(analyze_scenario(scenario, client))

    assert len(AGENT_ROLES) == 5
    assert len(client.calls) == 5
    assert [agent.id for agent in result.agents] == [role.id for role in AGENT_ROLES]
    assert all(scenario in call[1] for call in client.calls)
    assert all(agent.analysis for agent in result.agents)
    assert result.recommendation == result.agents[-1].analysis
    assert "Final Recommendation:" in result.recommendation
    assert result.model == "test-model"

    decision_prompt = next(call[1] for call in client.calls if "Decision Agent" in call[0])
    response_prompt = next(call[1] for call in client.calls if "Response Generation Agent" in call[0])
    assert "Planning Agent output (JSON):" in decision_prompt
    assert "Research Agent output (JSON):" in decision_prompt
    assert "Analysis Agent output (JSON):" in decision_prompt
    assert "Decision Agent output (JSON):" in response_prompt
    assert "Planning Agent output (JSON):" in response_prompt

    planning_prompt = next(call[1] for call in client.calls if call[0].startswith("You are the Planning Agent"))
    assert "Prior agent outputs:" not in planning_prompt
    assert result.report["final_recommendation"].startswith("Confirm supplier ETA")
    assert result.decision_outcome == "conditional"
    assert result.requires_approval is True


def test_relevant_past_runs_are_injected_into_reasoning_agents_only() -> None:
    client = FakeChatClient()
    scenario = "Another vendor is delaying a critical component."
    past_runs = [{"run_id": "RUN-TESTMEMORY1", "scenario": "A supplier delayed a critical component.", "recommendation": "Pre-buy additional stock.", "created_at": None}]

    asyncio.run(analyze_scenario(scenario, client, past_runs=past_runs))

    assert len(client.calls) == 5
    response_system, response_prompt, _ = client.calls[-1]
    assert response_system.startswith("You are the Response Generation Agent")
    assert "RUN-TESTMEMORY1" not in response_prompt
    for _, user_prompt, _ in client.calls[:-1]:
        assert "RUN-TESTMEMORY1" in user_prompt


def test_scenario_without_past_runs_has_no_memory_block() -> None:
    client = FakeChatClient()
    asyncio.run(analyze_scenario("Evaluate this decision.", client))
    assert all("Relevant past" not in user_prompt for _, user_prompt, _ in client.calls)


def test_scenario_request_rejects_whitespace_only_input() -> None:
    with pytest.raises(ValidationError):
        ScenarioAnalysisRequest(scenario="   ")


def test_scenario_request_trims_surrounding_whitespace() -> None:
    request = ScenarioAnalysisRequest(scenario="  Evaluate this decision.  ")
    assert request.scenario == "Evaluate this decision."


def test_decision_rejects_action_prohibited_by_mandatory_constraint() -> None:
    decision = _normalize_decision({
        "decision_outcome": "final",
        "selected_option": "Hire additional staff",
        "decision": "Hire additional staff to reduce checkout queues.",
        "human_review_required": False,
    })
    issues = validate_decision(
        decision,
        {"mandatory_constraints": ["Cannot hire additional staff"]},
        {"options": [{"name": "Hire additional staff", "constraint_violations": ["Cannot hire additional staff"]}]},
    )

    assert any(issue["field"] == "constraint_check" for issue in issues)


def test_research_normalization_preserves_universal_evidence_schema() -> None:
    understanding = build_scenario_understanding(
        "Budget is 50000 units. The supplier deadline is next month."
    )
    research, research_notes = _normalize_research(
        {
            "known_evidence": ["Budget is 50000 units."],
            "constraints": ["The deadline is next month."],
            "missing_information": [
                {
                    "item": "Confirmed supplier capacity",
                    "why": "It determines whether the supplier can meet demand",
                    "verify": "Request a signed capacity statement",
                    "owner": "Procurement",
                    "priority": "high",
                    "alternative": "Switch supplier",
                    "evidence_expected": "Written capacity confirmation",
                },
                {
                    "item": "Confirmed supplier capacity",
                    "why": "Duplicate",
                    "verify": "Duplicate",
                    "owner": "Procurement",
                    "priority": "high",
                },
            ],
            "research_findings": [
                {
                    "finding": "A shortage may occur",
                    "evidence_status": "inferred",
                    "evidence_basis": "Logical implication from the delivery uncertainty",
                    "confidence": "medium",
                }
            ],
            "verification_actions": [
                {
                    "what": "Confirm supplier capacity",
                    "why": "Avoid selecting an infeasible supplier",
                    "how": "Ask Procurement for a written statement",
                    "owner": "Procurement",
                    "priority": "high",
                    "affects_alternative": "Switch supplier",
                    "expected_result": "Capacity confirmation",
                }
            ],
            "assumptions": ["Supplier capacity remains constant"],
            "contradictions": [],
            "sources": [],
            "risks": [
                {
                    "risk": "A confirmed capacity shortfall",
                    "risk_type": "operational",
                    "likelihood": "unknown",
                    "impact": "high",
                }
            ],
            "evidence_confidence": "medium",
            "research_limitations": "No external research connected.",
        },
        "Budget is 50000 units. The supplier deadline is next month.",
        {
            "understanding": understanding,
            "planning": {
                "explicit_facts": ["Budget is 50000 units."],
                "constraints": ["The supplier deadline is next month."],
            },
        },
    )

    assert "Budget is 50000 units." in research["known_evidence"]
    assert "The supplier deadline is next month." in research["known_evidence"]
    assert len(research["missing_information"]) >= 1


def test_ollama_retries_once_with_a_bounded_output_limit() -> None:
    client = OllamaClient()
    with patch.object(
        client,
        "_chat_once",
        new_callable=AsyncMock,
        side_effect=[
            OllamaOutputLimitError("output limit reached"),
            "Completed recommendation.",
        ],
    ) as chat:
        response = asyncio.run(client.chat(system_prompt="system", user_prompt="scenario", num_predict=350))
    assert response == "Completed recommendation."
    assert chat.await_count == 2
    assert chat.await_args_list[0].kwargs["num_predict"] == 350
    assert chat.await_args_list[1].kwargs["num_predict"] == 450


def test_truncated_json_is_salvaged_locally_without_regeneration() -> None:
    from backend.workflow.json_utils import close_truncated_json_object

    cut = (
        '{"objective":"Keep supply running","explicit_facts":["Supplier is 12 days late"],'
        '"options":[{"name":"Expedite from alternate supplier","risks":[{"risk":"Higher cost"'
    )
    salvaged = close_truncated_json_object(cut)
    assert salvaged is not None
    assert salvaged["objective"] == "Keep supply running"
    assert salvaged["explicit_facts"] == ["Supplier is 12 days late"]
    assert close_truncated_json_object("not json at all") is None


def test_call_json_output_limit_is_bounded_and_not_reported_as_unavailable() -> None:
    class AlwaysTruncatedClient:
        def __init__(self) -> None:
            self.calls = 0

        async def chat(self, *, system_prompt: str, user_prompt: str, num_predict: int) -> str:
            self.calls += 1
            raise OllamaOutputLimitError("output limit reached")

    client = AlwaysTruncatedClient()
    with pytest.raises(ValueError):
        asyncio.run(
            _call_json(AGENT_ROLES[0], "A supplier is late.", {"understanding": {}}, "", client)
        )
    assert client.calls == 1


def test_json_extracts_object_from_wrapped_text() -> None:
    parsed = extract_json_object("Here is the result:\n```json\n{\"a\": 1, \"b\": [2]}\n```")
    assert parsed == {"a": 1, "b": [2]}


def test_validation_flags_missing_review_reason() -> None:
    issues = validate_decision(
        {"decision": "Do X", "human_review_required": True, "human_review_reason": "None", "alternatives_considered": []},
        {"budget_amount": None},
        {"options": [{"name": "A"}, {"name": "B"}]},
    )
    assert any(i["field"] == "human_review_reason" for i in issues)


def test_context_splits_multiline_template_scenarios() -> None:
    understanding = build_scenario_understanding(
        "Decision type: Supplier delay\n"
        "Goal: Keep the product launch on schedule.\n"
        "Deadline: Must ship by 2026-02-01.\n"
        "Known facts: Supplier might delay by four weeks."
    )
    assert len(understanding["evidence_items"]) >= 3
    assert any("Must ship by 2026-02-01" in item for item in understanding["constraints"])
    assert any("might delay" in item for item in understanding["unknowns"])


def test_json_extracts_object_when_trailing_prose_has_braces() -> None:
    parsed = extract_json_object('Result: {"a": 1, "b": "ok"} Note: keep {placeholders} out.')
    assert parsed == {"a": 1, "b": "ok"}


def test_validation_checks_cost_amount_alternatives_and_risk_assessment() -> None:
    analysis_issues = validate_analysis(
        {
            "options": [
                {"name": "Option A", "cost_amount": 50000, "feasibility": "High", "risks": [{"risk": "R1"}]},
                {"name": "Option B", "cost_amount": 5000, "feasibility": "High", "risks": [{"risk": "R2"}]},
            ],
            "decision_matrix": {"rows": []},
        },
        {"budget_amount": 10000},
    )
    assert any(i["field"] == "budget" for i in analysis_issues)

    decision_issues = validate_decision(
        {
            "selected_option": "Option B",
            "decision_outcome": "final",
            "human_review_required": False,
            "alternatives_considered": [{"name": "Option A", "reason_not_selected": "Over budget"}],
        },
        {"budget_amount": 10000},
        {"options": [{"name": "Option A"}, {"name": "Option B"}]},
    )
    assert not any(i["field"] == "rejected_alternatives" for i in decision_issues)

    report_issues = validate_report(
        {
            "original_objective": "Stay in budget",
            "risk_assessment": "Low risk",
            "assumptions_and_limitations": ["None"],
            "human_review": "NO",
            "final_recommendation": "Pick Option B",
        },
        {"decision_outcome": "final"},
    )
    assert report_issues == []


def test_conditional_report_accepts_verified_wording() -> None:
    issues = validate_report(
        {
            "final_recommendation": (
                "Ensure the order status is verified through customer service."
            )
        },
        {"decision_outcome": "conditional"},
    )

    assert not [
        issue for issue in issues
        if issue["field"] == "final_recommendation" and issue["severity"] == "error"
    ]


def test_information_requests_do_not_require_decision_alternatives() -> None:
    issues = validate_analysis(
        {"options": [], "decision_matrix": {}},
        {},
        "I ordered a mobile phone. Please check my order status.",
    )

    assert not [
        issue for issue in issues
        if issue["field"] == "options" and issue["severity"] == "error"
    ]


def test_qualified_conditional_decision_does_not_require_review_for_optional_missing_info() -> None:
    raw_decision = {
        "decision_outcome": "conditional",
        "selected_option": "Verify in the authenticated order page",
        "decision": "Verify the order status in the authenticated order page.",
        "next_steps": ["Open the authenticated order page and confirm the status."],
        "human_review_reason": "The live order status is not available in this workflow.",
        "human_review_required": True,
    }
    decision = _normalize_decision(raw_decision)
    review_required, reason = _review_assessment(decision)

    assert decision["human_review_required"] is True
    assert review_required is False
    assert reason is None
    assert _missing_information_requires_review(
        {"missing_information": [{"item": "Current delivery status", "priority": "medium"}]},
        decision,
        qualified=True,
        has_missing=True,
        informational_request=True,
    ) == (False, None)


def test_critical_missing_information_still_requires_review_for_qualified_advice() -> None:
    requires_review, reason = _missing_information_requires_review(
        {"missing_information": [{"item": "Identity verification", "priority": "critical"}]},
        {
            "decision_outcome": "conditional",
            "decision": "Verify identity before sharing order information.",
            "next_steps": ["Confirm the account owner."],
        },
        qualified=True,
        has_missing=True,
        informational_request=True,
    )

    assert requires_review is True
    assert reason and reason.startswith("Critical information")


def test_qualified_advice_default_does_not_request_review() -> None:
    decision = _normalize_decision({
        "decision_outcome": "conditional",
        "decision": "Verify the status using the authenticated order page.",
        "next_steps": ["Check the account's order page."],
    })

    assert decision["human_review_required"] is False


def test_order_status_request_ignores_only_optional_delivery_details() -> None:
    requires_review, reason = _missing_information_requires_review(
        {
            "missing_information": [
                {"item": "Delivery status", "priority": "high"},
                {"item": "Update method", "priority": "high"},
            ]
        },
        {
            "decision_outcome": "conditional",
            "decision": "Contact customer service to verify the order status.",
            "next_steps": [],
        },
        qualified=False,
        has_missing=True,
        informational_request=True,
    )

    assert requires_review is False
    assert reason is None


def test_conditional_report_adds_qualification_language() -> None:
    report = _normalize_report(
        {"final_recommendation": "Update the order status and inform the customer."},
        {
            "decision_outcome": "conditional",
            "selected_option": "Contact customer service",
            "decision": "Contact customer service.",
            "human_review_required": True,
            "human_review_reason": "The live status is unavailable.",
        },
        {"objective": "Check an order status."},
    )

    assert report["final_recommendation"].startswith("Before acting, verify")


def test_agent_error_triggers_review_and_falls_back_cleanly() -> None:
    class FailingResponseClient(FakeChatClient):
        async def chat(self, *, system_prompt: str, user_prompt: str, num_predict: int) -> str:
            if "Response Generation Agent" in system_prompt:
                raise RuntimeError("LLM timeout")
            return await super().chat(system_prompt=system_prompt, user_prompt=user_prompt, num_predict=num_predict)

    result = asyncio.run(analyze_scenario("A supplier may miss next month's deliveries.", FailingResponseClient()))
    assert result.requires_approval is True
    assert result.agents[-1].status == "error"
    assert "Confirm supplier ETA" in result.recommendation


def test_invalid_llm_json_is_reported_as_agent_error(caplog) -> None:
    class InvalidPlanningClient(FakeChatClient):
        async def chat(self, *, system_prompt: str, user_prompt: str, num_predict: int) -> str:
            if "Planning Agent" in system_prompt:
                return "not valid JSON"
            return await super().chat(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                num_predict=num_predict,
            )

    result = asyncio.run(
        analyze_scenario(
            "A supplier may miss next month's deliveries.",
            InvalidPlanningClient(),
        )
    )

    assert result.agents[0].status == "error"
    assert "invalid JSON" in result.agents[0].error
    assert result.agent_statuses[0].status == "error"
    assert "Scenario agent execution failed: agent=planning" in caplog.text
