import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from backend.agents.roles import AGENT_ROLES
from backend.api.schemas.scenarios import AgentAnalysisResponse, ScenarioAnalysisRequest
from backend.llm.ollama_client import OllamaClient, OllamaOutputLimitError
from backend.workflow.context import build_scenario_understanding
from backend.workflow.json_utils import extract_json_object
from backend.workflow.scenario_analysis import (
    _missing_information_requires_review,
    _normalize_decision,
    _normalize_plan,
    _normalize_report,
    _normalize_research,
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
            return '{"options":[{"name":"Confirm ETA and stock","description":"Verify facts first","benefits":["Low risk"],"disadvantages":["Takes time"],"risks":[{"risk":"Delay persists","likelihood":"medium","impact":"medium","severity":"medium","mitigation":"Prepare backup"}],"prerequisites":[],"dependencies":[],"estimated_cost":"Unknown","cost_basis":"No cost stated","time_required":"1-2 days","feasibility":"High","evidence_used":["Scenario"],"confidence":"high"},{"name":"Switch supplier now","description":"Use alternate supplier","benefits":["Faster if available"],"disadvantages":["Unknown cost/availability"],"risks":[{"risk":"Higher cost","likelihood":"medium","impact":"high","severity":"high","mitigation":"Get quote first"}],"prerequisites":["Alternate supplier available"],"dependencies":[],"estimated_cost":"Unknown","cost_basis":"No quote","time_required":"Unknown","feasibility":"Conditional","evidence_used":["Scenario"],"confidence":"low"},{"name":"Prepare a staged backup","description":"Verify facts while preparing a reversible contingency","benefits":["Preserves options"],"disadvantages":["Requires coordination"],"risks":[{"risk":"Preparation uses staff time","likelihood":"low","impact":"low","severity":"low","mitigation":"Assign an owner"}],"prerequisites":[],"dependencies":[],"estimated_cost":"Unknown","cost_basis":"No cost stated","time_required":"Unknown","feasibility":"Conditional","evidence_used":["Scenario"],"confidence":"medium"}],"comparison_summary":"Verifying facts is safer first.","cost_benefit_analysis":"No costs known.","feasibility_analysis":"Switch is conditional.","risk_comparison":"Switch has higher unknown risk.","recommended_direction":"Verify first.","analysis_limitations":["Costs unknown"]}'
        if "Decision Agent" in system_prompt:
            return '{"decision_outcome":"conditional","selected_option":"Confirm ETA and stock","decision":"Confirm supplier ETA and current stock before committing to a backup supplier.","reason":"Key facts are missing.","alternatives_considered":[{"name":"Switch supplier now","reason_not_selected":"Availability and cost are unknown."},{"name":"Prepare a staged backup","reason_not_selected":"Prepare only if verification indicates a likely shortage."}],"facts_used":["Supplier may miss next month deliveries."],"assumptions":["A short delay is possible."],"missing_information":["Confirmed ETA","Current stock"],"risks":["Stockout if delay is long"],"mitigations":["Prepare backup quote"],"decision_triggers":["If ETA slips beyond next month, request backup quote."],"next_steps":["Contact supplier for confirmed ETA.","Check stock against demand."],"contingency_plan":["If shortage confirmed, request backup supplier quote."],"human_review_required":true,"human_review_reason":"Critical ETA and stock information is missing.","confidence":"medium","estimated_cost_amount":null,"budget_feasible":null,"deadline_feasible":null}'
        if "Response Generation Agent" in system_prompt:
            return '{"executive_summary":"Verify supplier ETA and stock before spending.","original_objective":"Handle the supplier delay.","planning_summary":"Planning framed the decision and missing facts.","research_summary":"Research identified missing ETA/stock evidence.","evidence_and_sources":["Scenario only; no external sources connected."],"missing_information":["Confirmed ETA","Current stock"],"alternatives_comparison":"Verifying facts first is lower risk than switching immediately.","decision_matrix_summary":"Verification option scored highest on feasibility/risk.","risk_assessment":"Switching now has unknown cost/availability risk.","final_recommendation":"Confirm supplier ETA and current stock before committing to a backup supplier.","decision_justification":"Critical facts are missing.","rejected_alternatives":["Switch supplier now: cost and availability unknown."],"implementation_roadmap":["Contact supplier for ETA.","Check stock against demand."],"contingency_plan":["If shortage confirmed, request backup quote."],"assumptions_and_limitations":["No external research was performed.","Cost unknown."],"human_review":"YES - Critical ETA and stock information is missing.","final_conclusion":"Verify first, then act on confirmed shortage.","confidence":"medium"}'
        return "{}"


def test_role_clients_route_research_and_analysis_to_specialized_models() -> None:
    default_client = FakeChatClient()
    default_client.model = "qwen2.5:1.5b"
    research_client = FakeChatClient()
    research_client.model = "qwen3:8b"
    analysis_client = FakeChatClient()
    analysis_client.model = "deepseek-r1:8b"

    asyncio.run(
        analyze_scenario(
            "A supplier may miss next month's deliveries.",
            default_client,
            role_clients={
                "research": research_client,
                "analysis": analysis_client,
            },
        )
    )

    assert len(research_client.calls) == 1
    assert "Research Agent" in research_client.calls[0][0]
    assert len(analysis_client.calls) >= 1
    assert "Analysis Agent" in analysis_client.calls[0][0]


def test_specialized_prompts_require_professional_evidence_and_analysis() -> None:
    roles = {role.id: role for role in AGENT_ROLES}

    assert "professional" in roles["research"].system_prompt.casefold()
    assert "confirmed evidence" in roles["research"].system_prompt.casefold()
    assert "professional analysis" in roles["analysis"].system_prompt.casefold()
    assert "trade-offs" in roles["analysis"].system_prompt.casefold()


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
    assert "Confirm supplier ETA" in result.report["final_recommendation"]
    assert result.report["final_recommendation"].startswith(
        "Conditional pending human review:"
    )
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


def test_ollama_retries_once_with_a_larger_output_limit() -> None:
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
    assert chat.await_args_list[1].kwargs["num_predict"] == 700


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
            "implementation_roadmap": ["Confirm the budget with the finance owner and record the approved limit."],
            "final_recommendation": "Pick Option B",
        },
        {"decision_outcome": "final"},
    )
    assert report_issues == []


def test_validation_rejects_uncompared_options_and_generic_roadmaps() -> None:
    decision_issues = validate_decision(
        {
            "selected_option": "Option A",
            "decision": "Use Option A.",
            "alternatives_considered": [{"name": "Option B", "reason_not_selected": "Less feasible."}],
            "next_steps": ["Review the report."],
        },
        {},
        {"options": [{"name": "Option A"}, {"name": "Option B"}, {"name": "Option C"}]},
    )
    report_issues = validate_report(
        {
            "final_recommendation": "Use Option A.",
            "implementation_roadmap": ["Improve efficiency."],
            "human_review": "NO",
        },
        {"selected_option": "Option A", "decision": "Use Option A.", "human_review_required": True},
    )

    assert any(issue["field"] == "alternatives_considered" and issue["severity"] == "error" for issue in decision_issues)
    assert any(issue["field"] == "next_steps" and issue["severity"] == "error" for issue in decision_issues)
    assert any(issue["field"] == "implementation_roadmap" and issue["severity"] == "error" for issue in report_issues)
    assert any(issue["field"] == "human_review" and issue["severity"] == "error" for issue in report_issues)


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


def test_research_never_promotes_model_claims_or_citations_to_verified_evidence() -> None:
    scenario = "Quarterly sales declined while marketing spend remained constant."
    understanding = build_scenario_understanding(scenario)
    research = _normalize_research(
        {
            "known_evidence": ["Revenue fell 40% because of a competitor campaign."],
            "sources": [{"name": "Invented report", "reference": "https://invalid.test"}],
            "research_findings": [{
                "finding": "A competitor caused the decline.",
                "status": "VERIFIED",
                "source_or_reference": "https://invalid.test",
            }],
        },
        {"understanding": understanding},
    )

    assert research["known_evidence"] == [scenario]
    assert research["sources"] == []
    assert research["research_findings"][0]["status"] == "UNVERIFIED"
    assert research["research_findings"][0]["source_or_reference"] == ""


def test_missing_information_is_deduplicated_and_keeps_verification_details() -> None:
    normalized = _normalize_research({
        "missing_information": [
            {
                "item": "Current stock",
                "why_it_matters": "Determines whether a shortfall is imminent.",
                "how_to_verify": "Reconcile the inventory system with the latest physical count.",
                "owner": "Inventory control",
                "priority": "medium",
            },
            {
                "item": "current stock!",
                "why_it_matters": "Changes the required replenishment.",
                "owner": "Warehouse manager",
                "priority": "critical",
            },
        ]
    })

    assert len(normalized["missing_information"]) == 1
    missing = normalized["missing_information"][0]
    assert missing["priority"] == "critical"
    assert missing["how_to_verify"].startswith("Reconcile")
    assert missing["owner"] == "Inventory control"


def test_decision_carries_only_supported_facts_and_upstream_information() -> None:
    fact = "The current inventory count is not confirmed."
    decision = _normalize_decision(
        {
            "decision_outcome": "conditional",
            "selected_option": "Verify inventory",
            "decision": "Verify inventory before placing an order.",
            "facts_used": ["The company has 40 warehouses."],
        },
        {
            "planning": {
                "explicit_facts": [fact],
                "missing_information": ["Current inventory count"],
                "assumptions": ["The item is in active use."],
            },
            "research": {
                "known_evidence": [fact],
                "missing_information": [{
                    "item": "Current inventory count",
                    "why_it_matters": "Avoids over- or under-ordering.",
                    "how_to_verify": "Reconcile the inventory ledger.",
                    "owner": "Inventory control",
                    "priority": "high",
                }],
            },
        },
    )

    assert decision["facts_used"] == [fact]
    assert len(decision["missing_information"]) == 1
    assert "owner: Inventory control" in decision["missing_information"][0]
    assert "The company has 40 warehouses." not in decision["facts_used"]


def test_planning_criteria_are_scenario_specific_and_budget_is_input_grounded() -> None:
    finance = _normalize_plan(
        {},
        "Budget ceiling is USD 50k; choose a solution before next month.",
        build_scenario_understanding(
            "Budget ceiling is USD 50k; choose a solution before next month."
        ),
    )
    compliance = _normalize_plan(
        {},
        "A data-handling process must meet privacy regulations.",
        build_scenario_understanding(
            "A data-handling process must meet privacy regulations."
        ),
    )
    invented_budget = _normalize_plan(
        {"budget_amount": 50000},
        "A team needs to improve customer retention.",
        build_scenario_understanding("A team needs to improve customer retention."),
    )

    assert finance["budget_amount"] == 50000
    assert finance["budget_currency"] == "USD"
    assert "Financial sustainability" in {c["name"] for c in finance["evaluation_criteria"]}
    assert "Compliance and duty of care" in {c["name"] for c in compliance["evaluation_criteria"]}
    assert {c["name"] for c in finance["evaluation_criteria"]} != {
        c["name"] for c in compliance["evaluation_criteria"]
    }
    assert invented_budget["budget_amount"] is None


def test_selected_material_risk_cannot_be_published_as_ready(monkeypatch) -> None:
    scenario = "A production release can disrupt active customer transactions."
    options = [
        {
            "name": "Deploy the workaround",
            "risks": [{
                "risk": "Transactions may fail during deployment",
                "likelihood": "medium",
                "impact": "high",
                "severity": "high",
                "mitigation": "Run a staged deployment with rollback monitoring.",
            }],
        },
        {"name": "Delay release", "risks": [{"risk": "Delay", "severity": "low", "impact": "low", "mitigation": "Notify owners"}]},
        {"name": "Roll back", "risks": [{"risk": "Rollback effort", "severity": "low", "impact": "low", "mitigation": "Use the tested rollback procedure"}]},
    ]
    stage_data = {
        "planning": {
            "objective": "Maintain transaction reliability.",
            "explicit_facts": [scenario],
            "constraints": [],
            "mandatory_constraints": [],
            "evaluation_criteria": [{"name": "Reliability", "weight": 1}],
        },
        "research": {
            "known_evidence": [scenario],
            "missing_information": [],
            "research_findings": [],
            "sources": [],
            "contradictions": [],
            "assumptions": [],
            "research_limitations": "No external research connected.",
        },
        "analysis": {
            "options": options,
            "decision_matrix": {"rows": []},
            "root_causes": [],
        },
        "decision": {
            "decision_outcome": "final",
            "decision_status": "ready_for_implementation",
            "selected_option": "Deploy the workaround",
            "decision": "Deploy the workaround.",
            "reason": "It addresses the release issue.",
            "alternatives_considered": [
                {"name": "Delay release", "reason_not_selected": "Does not address current impact."},
                {"name": "Roll back", "reason_not_selected": "Use only if staged deployment fails."},
            ],
            "facts_used": [scenario],
            "assumptions": [],
            "missing_information": [],
            "risks": [],
            "mitigations": [],
            "next_steps": ["Run a staged deployment and monitor transaction success."],
            "contingency_plan": ["Roll back if transaction failures increase."],
            "human_review_required": False,
            "human_review_reason": "None",
            "confidence": "high",
        },
        "response": {
            "executive_summary": "A release option is available.",
            "original_objective": "Maintain transaction reliability.",
            "risk_assessment": "Deployment may interrupt transactions.",
            "final_recommendation": "Deploy the workaround.",
            "decision_justification": "It addresses the release issue.",
            "implementation_roadmap": ["Run the staged deployment and record the transaction success metric."],
            "assumptions_and_limitations": ["Scenario-only evidence."],
            "human_review": "NO",
        },
    }

    async def fake_run_agent(role, scenario_text, context, client, memory_context=""):
        structured = stage_data[role.id]
        return (
            AgentAnalysisResponse(
                id=role.id,
                name=role.name,
                focus=role.focus,
                analysis="test output",
                structured=structured,
            ),
            structured,
            [],
        )

    monkeypatch.setattr("backend.workflow.scenario_analysis._run_agent", fake_run_agent)
    result = asyncio.run(analyze_scenario(scenario, FakeChatClient()))
    decision = next(agent.structured for agent in result.agents if agent.id == "decision")

    assert result.requires_approval is True
    assert result.decision_outcome == "conditional"
    assert decision["decision_status"] == "pending_human_review"
    assert decision["human_review_required"] is True
    assert result.report["human_review"].startswith("YES -")
    assert result.report["final_recommendation"].startswith(
        "Conditional pending human review:"
    )
    assert all(status.status == "completed" for status in result.agent_statuses)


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
