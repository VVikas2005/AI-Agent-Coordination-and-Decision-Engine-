import asyncio

import pytest
from fastapi import HTTPException

from backend.api.routes import scenarios
from backend.workflow import memory_bridge
from backend.workflow.scenario_analysis import analyze_scenario
from database.models import DatabaseConnectionError
from memory import shared_memory


class FakeClient:
    model = "test-model"

    def __init__(self) -> None:
        self.prompts: list[tuple[str, str]] = []

    async def chat(self, *, system_prompt: str, user_prompt: str, num_predict: int) -> str:
        self.prompts.append((system_prompt, user_prompt))
        return "output"


def _unavailable(*args, **kwargs):
    raise DatabaseConnectionError("down")


def test_analysis_continues_when_persistence_is_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(memory_bridge, "_schema_ready", False)
    monkeypatch.setattr(memory_bridge.postgre, "is_enabled", lambda: True)
    monkeypatch.setattr(memory_bridge.postgre, "init_schema", _unavailable)
    monkeypatch.setattr(memory_bridge.longterm, "retrieve_policy", _unavailable)
    memory = memory_bridge.RunMemory("A supplier is late.", "CUST-1001")

    result = asyncio.run(
        analyze_scenario("A supplier is late.", FakeClient(), memory)
    )

    assert result.run_id is None
    assert len(result.agents) == 5
    assert shared_memory.read_all_shared(memory._id) == {}


def test_analysis_loads_policy_and_saves_all_agent_traces(monkeypatch) -> None:
    traces = []
    statuses = []
    monkeypatch.setattr(memory_bridge, "_schema_ready", True)
    monkeypatch.setattr(memory_bridge.postgre, "is_enabled", lambda: True)
    monkeypatch.setattr(
        memory_bridge.workflowruns,
        "create_workflow_run",
        lambda **kwargs: kwargs,
    )
    monkeypatch.setattr(
        memory_bridge.workflowruns,
        "update_workflow_status",
        lambda run_id, status, **kwargs: statuses.append(status),
    )
    monkeypatch.setattr(
        memory_bridge.workflowruns,
        "update_workflow_context",
        lambda *args: {},
    )
    monkeypatch.setattr(
        memory_bridge.trace,
        "record_trace",
        lambda run_id, step, agent, *args: traces.append((step, agent)),
    )
    monkeypatch.setattr(
        memory_bridge.longterm,
        "retrieve_policy",
        lambda *args, **kwargs: [
            {"policy_id": "POL-1", "title": "Refunds", "content": "Refund rule."}
        ],
    )
    client = FakeClient()
    memory = memory_bridge.RunMemory("Refund request.")

    result = asyncio.run(
        analyze_scenario("Refund request.", client, memory)
    )

    assert result.run_id == memory._id
    assert sorted(traces) == [
        (1, "planning"),
        (2, "research"),
        (3, "analysis"),
        (4, "decision"),
        (5, "response"),
    ]
    assert statuses == ["completed"]
    assert sum("POL-1" in prompt for _, prompt in client.prompts) == 4


def test_run_trace_endpoint_is_scoped_to_owning_user(monkeypatch) -> None:
    monkeypatch.setattr(
        scenarios.workflowruns,
        "get_workflow_run",
        lambda run_id: {"run_id": run_id, "customer_id": "user-1"},
    )
    monkeypatch.setattr(
        scenarios.trace,
        "get_traces",
        lambda run_id: [{"run_id": run_id, "agent": "planning"}],
    )

    result = asyncio.run(scenarios.get_run("RUN-1", {"id": "user-1"}))
    assert result["trace"][0]["agent"] == "planning"

    with pytest.raises(HTTPException) as error:
        asyncio.run(scenarios.get_run("RUN-1", {"id": "other-user"}))
    assert error.value.status_code == 404
