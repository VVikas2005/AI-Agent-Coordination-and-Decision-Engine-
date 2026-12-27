"""Regression coverage for the Research Agent's structured evidence output."""
from __future__ import annotations

import asyncio
import json

from backend.workflow.context import build_scenario_understanding
from backend.workflow.scenario_analysis import (
    _dedupe_key,
    _dedupe_missing_items,
    _normalize_research,
    analyze_scenario,
)
from backend.workflow.validation import validate_research

SUPPLIER_DELAY = (
    "This is a supplier delay scenario. "
    "The objective is to keep the product launch on schedule despite a late component. "
    "The deadline is Launch date: 2026-02-01. "
    "The budget is Expedited shipping budget up to $20,000. "
    "We know that supplier confirmed a 4-week delay; 3 weeks of safety stock remains. "
    "The constraints that must be respected are No approved second supplier; quality checks still required. "
    "The affected stakeholders are Operations, product manager, sales team."
)


class SparseResearchClient:
    """Role-aware client where Research returns the reported empty-array failure."""

    model = "test-model"

    def __init__(self, research_response: str | None = None) -> None:
        self.calls: list[tuple[str, str, int]] = []
        self.research_response = research_response or json.dumps({
            "known_evidence": [],
            "missing_information": [],
            "possible_strategies": [],
            "research_findings": [],
            "unverified_claims": [],
            "assumptions": [],
            "contradictions": [],
            "sources": [],
            "verification_actions": [],
            "research_limitations": (
                "The scenario lacks information on the specific supplier, product, or product launch details, "
                "making it difficult to provide a detailed research plan or findings."
            ),
        })

    async def chat(self, *, system_prompt: str, user_prompt: str, num_predict: int) -> str:
        self.calls.append((system_prompt, user_prompt, num_predict))
        if "Planning Agent" in system_prompt:
            return json.dumps({
                "objective": "Keep the product launch on schedule despite a late component.",
                "decision_type": "supplier_risk_mitigation",
                "explicit_facts": [
                    "Supplier confirmed a 4-week delay",
                    "3 weeks of safety stock remain",
                    "Launch date: 2026-02-01",
                    "Expedited shipping budget up to $20,000",
                    "Quality checks still required",
                ],
                "assumptions": [],
                "constraints": ["No approved second supplier", "Quality checks still required"],
                "mandatory_constraints": ["No approved second supplier", "Quality checks still required"],
                "stakeholders": ["Operations", "product manager", "sales team"],
                "budget_amount": 20000,
                "deadline": "2026-02-01",
                "evaluation_criteria": [{"name": "Launch continuity", "weight": 1.0, "reason": "keep launch date"}],
                "tasks": [{"task": "Confirm ETA", "owner_agent": "Research Agent", "priority": "high", "depends_on": [], "success_signal": "ETA confirmed"}],
                "missing_information": ["Confirmed supplier ETA"],
                "risks": ["Stockout before launch"],
                "success_criteria": ["Launch on schedule"],
                "execution_plan": ["Confirm ETA", "Compare options"],
            })
        if "Research Agent" in system_prompt:
            return self.research_response
        if "Analysis Agent" in system_prompt:
            return json.dumps({
                "options": [{
                    "name": "Verify ETA and expedite within budget",
                    "description": "Confirm supplier ETA, then expedite if feasible",
                    "benefits": ["Keeps launch on schedule if feasible"],
                    "disadvantages": ["Requires verification"],
                    "risks": [{"risk": "ETA still slips", "likelihood": "medium", "impact": "high", "severity": "high", "mitigation": "Confirm before committing"}],
                    "prerequisites": ["Confirmed ETA"],
                    "dependencies": [],
                    "estimated_cost": "Up to $20,000",
                    "cost_basis": "Scenario budget",
                    "time_required": "Pending ETA",
                    "feasibility": "Conditional",
                    "evidence_used": ["Supplier confirmed a 4-week delay"],
                    "confidence": "medium",
                }, {
                    "name": "Delay product launch",
                    "description": "Move launch date until supplier recovers",
                    "benefits": ["Avoids expedited shipping spend"],
                    "disadvantages": ["Misses stated launch deadline"],
                    "risks": [{"risk": "Sales impact", "likelihood": "high", "impact": "high", "severity": "high", "mitigation": "Confirm with sales team"}],
                    "prerequisites": ["Stakeholder approval"],
                    "dependencies": [],
                    "estimated_cost": "Unknown",
                    "cost_basis": "Not stated",
                    "time_required": "Depends on supplier ETA",
                    "feasibility": "Conditional",
                    "evidence_used": ["Launch date: 2026-02-01"],
                    "confidence": "low",
                }],
                "comparison_summary": "Verification before commitment is safer.",
                "cost_benefit_analysis": "Expedited shipping is bounded by $20,000.",
                "feasibility_analysis": "Depends on confirmed ETA and quality checks.",
                "risk_comparison": "Unverified ETA is the main risk.",
                "recommended_direction": "Verify ETA and stock before committing.",
                "analysis_limitations": ["ETA not confirmed"],
            })
        if "Decision Agent" in system_prompt:
            return json.dumps({
                "decision_outcome": "conditional",
                "selected_option": "Verify ETA and expedite within budget",
                "decision": "Confirm ETA and safety stock burn before authorizing expedited shipping.",
                "reason": "Critical delivery and inventory facts are unverified.",
                "alternatives_considered": [],
                "facts_used": ["Supplier confirmed a 4-week delay", "Launch date: 2026-02-01"],
                "assumptions": [],
                "missing_information": ["Confirmed ETA"],
                "risks": ["Stockout before launch"],
                "mitigations": ["Confirm ETA first"],
                "decision_triggers": ["If ETA threatens 2026-02-01, request expedited quote"],
                "next_steps": ["Request written ETA from supplier"],
                "contingency_plan": ["Reassess with confirmed ETA"],
                "human_review_required": True,
                "human_review_reason": "Critical ETA information is missing.",
                "confidence": "medium",
                "estimated_cost_amount": None,
                "budget_feasible": None,
                "deadline_feasible": None,
            })
        if "Response Generation Agent" in system_prompt:
            return json.dumps({
                "executive_summary": "Verify supplier ETA before spending.",
                "original_objective": "Keep the product launch on schedule.",
                "planning_summary": "Planning framed the supplier delay.",
                "research_summary": "Research preserved scenario facts and generated verification actions.",
                "evidence_and_sources": ["Scenario only; no external sources connected."],
                "missing_information": ["Confirmed ETA"],
                "alternatives_comparison": "Verification first is lower risk.",
                "decision_matrix_summary": "Verification option scored highest on feasibility.",
                "risk_assessment": "Stockout risk if ETA is not confirmed.",
                "final_recommendation": "Confirm supplier ETA and stock before authorizing expedited shipping.",
                "decision_justification": "Critical ETA information is missing.",
                "rejected_alternatives": [],
                "implementation_roadmap": ["Request written supplier ETA."],
                "contingency_plan": ["Reassess if ETA slips."],
                "assumptions_and_limitations": ["No external research was performed."],
                "human_review": "YES - Critical ETA information is missing.",
                "final_conclusion": "Verify first, then act.",
                "confidence": "medium",
            })
        return "{}"


def test_sparse_research_output_is_enriched_without_fabrication() -> None:
    client = SparseResearchClient()
    result = asyncio.run(analyze_scenario(SUPPLIER_DELAY, client))

    assert len(client.calls) == 5
    assert [agent.id for agent in result.agents] == ["planning", "research", "analysis", "decision", "response"]
    assert all(agent.status == "completed" for agent in result.agents)
    assert not [issue for issue in result.validation if issue.severity == "error"]

    research = next(agent for agent in result.agents if agent.id == "research")
    structured = research.structured
    known = "\n".join(structured["known_evidence"])
    for expected in (
        "2026-02-01",
        "$20,000",
        "4-week delay",
        "3 weeks of safety stock",
        "No approved second supplier",
        "quality checks still required",
        "Operations",
        "product manager",
        "sales team",
    ):
        assert expected in known

    assert structured["research_findings"][0]["status"] == "NOT_PERFORMED"
    assert "External research was not performed" in structured["research_findings"][0]["finding"]
    assert structured["research_limitations"].count("External research was not performed") == 1
    assert [s["origin"] for s in structured["sources"]] == ["user-provided scenario"]
    assert structured["unverified_claims"] == []
    assert structured["assumptions"] == []
    assert structured["contradictions"] == []

    assert structured["missing_information"]
    assert structured["verification_actions"]
    critical_missing = [m for m in structured["missing_information"] if m["priority"] == "critical"]
    assert critical_missing
    action_blob = " ".join(
        " ".join(str(a.get(field, "")) for field in ("what_to_verify", "how_to_verify", "owner", "expected_outcome"))
        for a in structured["verification_actions"]
    )
    for entry in critical_missing:
        assert any(a["what_to_verify"] == entry["item"] for a in structured["verification_actions"])
        assert entry["why_it_matters"] and entry["how_to_verify"] and entry["owner"]
    for action in structured["verification_actions"]:
        assert all(action[field] for field in ("what_to_verify", "how_to_verify", "owner", "expected_outcome"))
    assert "4-week delay" in action_blob or "2026-02-01" in action_blob

    assert "- None" not in research.analysis
    assert "No critical missing information was identified" not in research.analysis
    assert not [i for i in validate_research(
        structured, SUPPLIER_DELAY, build_scenario_understanding(SUPPLIER_DELAY)
    ) if i["severity"] in {"error", "warning"}]


def test_uncertain_wording_is_not_promoted_to_known_evidence() -> None:
    scenario = "The supplier may miss the 2026-02-01 launch; the new delivery date is unconfirmed."
    understanding = build_scenario_understanding(scenario)
    context = {"understanding": understanding, "planning": {"explicit_facts": [], "stakeholders": []}}
    ready, notes = _normalize_research({"known_evidence": [], "research_limitations": ""}, scenario, context)

    assert notes == []
    assert not any("may miss" in item.lower() or "unconfirmed" in item.lower() for item in ready["known_evidence"])
    assert any("may miss" in c["claim"].lower() for c in ready["unverified_claims"])
    assert all(c["why_unverified"] and c["how_to_verify"] for c in ready["unverified_claims"])


def test_month_named_date_is_preserved_as_known_evidence() -> None:
    scenario = "The launch date is May 2026 and the budget is $20,000."
    context = {"understanding": build_scenario_understanding(scenario), "planning": {"explicit_facts": []}}
    ready, _ = _normalize_research({"known_evidence": []}, scenario, context)
    assert "The launch date is May 2026 and the budget is $20,000." in ready["known_evidence"]
    assert ready["unverified_claims"] == []


def test_fabricated_external_sources_and_findings_are_rejected() -> None:
    client = SparseResearchClient(research_response=json.dumps({
        "known_evidence": [],
        "missing_information": [],
        "research_findings": [{
            "finding": "Market report says lead times rose 40%.",
            "evidence_basis": "external report",
            "confidence": "high",
            "source_or_reference": "https://example.com/fake-report",
            "status": "VERIFIED",
            "origin": "external web search",
        }],
        "sources": [{
            "name": "Fake industry report",
            "reference": "https://example.com/fake-report",
            "origin": "external retrieved source",
            "credibility": "high",
        }],
        "unverified_claims": [],
        "assumptions": [],
        "contradictions": [],
        "verification_actions": [],
        "research_limitations": "External research was not performed; no external research tool or supplied documents are connected.",
    }))

    result = asyncio.run(analyze_scenario(SUPPLIER_DELAY, client))
    research = next(agent for agent in result.agents if agent.id == "research")
    structured = research.structured

    assert not [i for i in result.validation if i.severity == "error"]
    assert all("example.com" not in str(s) for s in structured["sources"])
    assert [s["name"] for s in structured["sources"]] == ["User-provided scenario"]
    assert all("40%" not in f["finding"] for f in structured["research_findings"])
    assert structured["research_findings"][0]["status"] == "NOT_PERFORMED"
    assert structured["research_limitations"].count("External research was not performed") == 1


def test_research_normalization_is_idempotent() -> None:
    scenario = SUPPLIER_DELAY
    context = {"understanding": build_scenario_understanding(scenario), "planning": {"stakeholders": []}}
    first, notes1 = _normalize_research({
        "known_evidence": ["Supplier confirmed a 4-week delay"],
        "missing_information": [],
        "research_findings": [],
        "sources": [],
        "verification_actions": [],
        "research_limitations": "External research was not performed; no external tool available.",
    }, scenario, context)
    second, notes2 = _normalize_research(first, scenario, context)

    assert notes1 == notes2 == []
    assert first == second


def test_evidence_missing_deduplicates_rich_and_plain_variants() -> None:
    items = [
        "Confirmed supplier ETA",
        "Confirmed supplier ETA | why: Affects launch | owner: Procurement | verify: Email supplier",
        "Confirmed supplier ETA",
    ]
    assert _dedupe_missing_items(items) == ["Confirmed supplier ETA"]


def test_generic_meta_labels_are_not_treated_as_missing_information() -> None:
    context = {"understanding": build_scenario_understanding(SUPPLIER_DELAY), "planning": {"stakeholders": []}}
    ready, _ = _normalize_research({
        "known_evidence": [],
        "missing_information": [
            {"item": "Explicit facts", "priority": "critical"},
            {"item": "Budget amount", "priority": "critical"},
            {"item": "Stakeholders", "priority": "critical"},
            {"item": "Confirmed supplier ETA", "priority": "critical"},
        ],
    }, SUPPLIER_DELAY, context)
    names = [m["item"] for m in ready["missing_information"]]
    assert "Explicit facts" not in names
    assert "Budget amount" not in names
    assert "Stakeholders" not in names
    assert any("ETA" in name for name in names)


def test_canonical_delay_gaps_do_not_share_verification_outcomes() -> None:
    context = {"understanding": build_scenario_understanding(SUPPLIER_DELAY), "planning": {"stakeholders": []}}
    ready, _ = _normalize_research({"known_evidence": [], "missing_information": []}, SUPPLIER_DELAY, context)
    actions = {_dedupe_key(a["what_to_verify"]): a for a in ready["verification_actions"]}

    quality_key = _dedupe_key(
        "Duration and acceptance criteria of mandatory quality checks for expedited or alternate components"
    )
    budget_gaps = [
        a for what, a in actions.items()
        if "expedited shipping quote" in what
    ]
    assert quality_key in actions
    assert "inspection" in actions[quality_key]["expected_outcome"].lower()
    assert "$20,000" not in actions[quality_key]["expected_outcome"]
    assert budget_gaps
    assert "$20,000" in budget_gaps[0]["expected_outcome"]


def test_validate_research_flags_lost_facts_and_unbacked_critical_gaps() -> None:
    understanding = build_scenario_understanding(SUPPLIER_DELAY)
    issues = validate_research(
        {
            "known_evidence": ["Supplier may miss the launch date."],
            "missing_information": [{
                "item": "Confirmed supplier ETA",
                "why_it_matters": "Launch feasibility",
                "how_to_verify": "Ask supplier",
                "owner": "Procurement",
                "priority": "critical",
            }],
            "verification_actions": [],
            "research_findings": [],
            "sources": [],
            "research_limitations": "",
        },
        SUPPLIER_DELAY,
        understanding,
    )
    fields = {(i["field"], i["severity"]) for i in issues}
    assert ("known_evidence", "warning") in fields
    assert ("verification_actions", "warning") in fields
