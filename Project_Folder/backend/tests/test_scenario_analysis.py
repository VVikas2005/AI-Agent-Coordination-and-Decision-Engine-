import asyncio
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from backend.agents.roles import AGENT_ROLES
from backend.api.schemas.scenarios import ScenarioAnalysisRequest
from backend.llm.ollama_client import OllamaClient, OllamaOutputLimitError
from backend.workflow.scenario_analysis import analyze_scenario


class FakeChatClient:
    model = "test-model"

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, int]] = []

    async def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        num_predict: int,
    ) -> str:
        self.calls.append((system_prompt, user_prompt, num_predict))
        if "Response Generation Agent" in system_prompt:
            return "Recommendation: run a limited pilot."
        return f"Findings from {system_prompt.split('.')[0]}."


def test_scenario_coordinates_independent_reviews_before_decision() -> None:
    client = FakeChatClient()
    scenario = "A supplier may miss next month's deliveries."

    result = asyncio.run(analyze_scenario(scenario, client))

    assert len(AGENT_ROLES) == 5
    assert len(client.calls) == 5
    assert [agent.id for agent in result.agents] == [
        role.id for role in AGENT_ROLES
    ]
    assert all(scenario in call[1] for call in client.calls)
    assert all(agent.analysis for agent in result.agents)
    assert result.recommendation == result.agents[-1].analysis
    assert "Recommendation:" in result.recommendation
    assert result.model == "test-model"
    assert len({call[0] for call in client.calls}) == 5
    decision_prompt = next(
        call[1] for call in client.calls
        if "Decision Agent" in call[0]
    )
    response_prompt = next(
        call[1] for call in client.calls
        if "Response Generation Agent" in call[0]
    )
    assert all(agent.name in decision_prompt for agent in result.agents[:3])
    assert result.agents[3].name in response_prompt
    for agent in result.agents[:3]:
        agent_prompt = next(
            call[1] for call in client.calls if agent.name in call[0]
        )
        assert "Prior agent outputs:" not in agent_prompt


def test_relevant_past_runs_are_injected_into_reasoning_agents_only() -> None:
    client = FakeChatClient()
    scenario = "Another vendor is delaying a critical component."
    past_runs = [
        {
            "run_id": "RUN-TESTMEMORY1",
            "scenario": "A supplier delayed a critical component.",
            "recommendation": "Pre-buy additional stock.",
            "created_at": None,
        }
    ]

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

    assert all(
        "Relevant past decisions" not in user_prompt
        for _, user_prompt, _ in client.calls
    )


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
        "_chat_sync",
        side_effect=[
            OllamaOutputLimitError("output limit reached"),
            "Completed recommendation.",
        ],
    ) as chat:
        response = asyncio.run(
            client.chat(
                system_prompt="system",
                user_prompt="scenario",
                num_predict=350,
            )
        )

    assert response == "Completed recommendation."
    assert chat.call_count == 2
    assert chat.call_args_list[1].args[-1] == 700
