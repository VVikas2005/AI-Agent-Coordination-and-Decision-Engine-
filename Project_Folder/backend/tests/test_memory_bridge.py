import asyncio
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from backend.api.routes import scenarios
from backend.workflow import memory_bridge
from database.models import DatabaseConnectionError

AGENT_IDS = ["planning", "research", "analysis", "decision", "response"]


def _unavailable(*args, **kwargs):
    raise DatabaseConnectionError("down")


def test_memory_start_continues_when_persistence_is_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(memory_bridge, "_schema_ready", False)
    monkeypatch.setattr(memory_bridge.postgre, "is_enabled", lambda: True)
    monkeypatch.setattr(memory_bridge.postgre, "init_schema", _unavailable)
    monkeypatch.setattr(memory_bridge.longterm, "retrieve_policy", _unavailable)
    memory = memory_bridge.RunMemory("A supplier is late.", "CUST-1001")

    context = asyncio.run(memory.start())

    assert context == ""
    assert memory.run_id is None
    assert memory.mongo_context_available is False
    assert memory_bridge.shared_memory.read_all_shared(memory._id) == {}


def test_memory_loads_policy_and_records_all_agent_traces(monkeypatch) -> None:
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
    memory = memory_bridge.RunMemory("Refund request.")

    context = asyncio.run(memory.start())
    for step, agent_id in enumerate(AGENT_IDS, start=1):
        asyncio.run(memory.record(step, agent_id, context, "output"))
    asyncio.run(memory.finish("Provide the refund steps."))

    assert memory.run_id == memory._id
    assert "POL-1" in context
    assert sorted(traces) == [(step, agent) for step, agent in enumerate(AGENT_IDS, 1)]
    assert statuses == ["completed"]


def test_run_detail_endpoint_is_scoped_to_owning_user(monkeypatch) -> None:
    document = {
        "_id": "doc-1",
        "run_id": "RUN-1",
        "scenario": "A supplier is late.",
        "model": "test-model",
        "recommendation": "Confirm the ETA.",
        "agent_count": 5,
        "agents": [],
        "created_at": datetime.now(timezone.utc),
    }

    def fake_get(run_id: str, *, user_id: str):
        return document if user_id == "user-1" else None

    monkeypatch.setattr(scenarios.scenario_runs, "get_scenario_run", fake_get)

    result = scenarios.get_scenario_run_route("RUN-1", {"id": "user-1"})
    assert result.run_id == "RUN-1"

    with pytest.raises(HTTPException) as error:
        scenarios.get_scenario_run_route("RUN-1", {"id": "other-user"})
    assert error.value.status_code == 404
