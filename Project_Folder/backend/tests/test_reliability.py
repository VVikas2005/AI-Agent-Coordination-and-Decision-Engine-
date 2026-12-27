"""Recovery from late databases, server crashes and malformed model output."""
import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

from backend import database as database_module
from backend.api.routes import scenarios as scenario_routes
from backend.main import app
from backend.workflow.scenario_analysis import analyze_scenario


class FlakyClient:
    """A MongoDB client whose server is not there until ``up`` is set."""

    def __init__(self):
        self.up = False
        self.admin = SimpleNamespace(command=self._ping)

    def _ping(self, _name):
        if not self.up:
            raise ServerSelectionTimeoutError("not running")

    def __getitem__(self, name):
        return SimpleNamespace(name=name)


def test_database_is_initialised_once_mongodb_appears(monkeypatch):
    prepared = []
    monkeypatch.setattr(database_module, "initialize_database", prepared.append)
    monkeypatch.setattr(database_module.scenario_runs, "ensure_indexes", lambda: None)
    monkeypatch.setattr(database_module.tool_executions, "ensure_indexes", lambda: None)
    state = SimpleNamespace(mongo_client=FlakyClient(), database=None)

    assert database_module.connect_database(state) is None
    state.mongo_client.up = True
    database = database_module.connect_database(state)

    assert database is not None and state.database is database
    assert database_module.connect_database(state) is database
    assert len(prepared) == 1


def test_unexpected_error_is_json_the_browser_can_read(monkeypatch):
    def boom():
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(scenario_routes, "AGENT_ROLES", SimpleNamespace(__iter__=boom))
    response = TestClient(app, raise_server_exceptions=False).get(
        "/api/agents", headers={"Origin": "http://localhost:5173"})

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.json() == {"detail": "The server hit an unexpected error. Try again."}
    assert "secret" not in response.text


ARRAY_FIELDS = (
    "missing_information", "research_findings", "sources", "options",
    "alternatives_considered", "contradictions", "unverified_claims",
)


class OddShapes:
    model = "test-model"

    def __init__(self, value):
        self.value = value

    async def chat(self, **_kwargs):
        reply = {name: self.value for name in ARRAY_FIELDS}
        reply["options"] = [{"name": "A", "risks": self.value}, {"name": "B"}]
        if not isinstance(self.value, str):
            reply["alternatives"] = self.value
        return json.dumps(reply)


@pytest.mark.parametrize("value", [3, 1.5, True, "one item", {"name": "x"}])
def test_scalar_where_an_array_is_expected_does_not_fail_agents(value):
    result = asyncio.run(analyze_scenario(f"Choose a vendor {uuid4().hex}.", OddShapes(value)))

    assert [agent.status for agent in result.agents] == ["completed"] * 5
