import asyncio

import pytest

from backend.api.routes import scenarios as scenario_routes
from backend.api.schemas.scenarios import ScenarioAnalysisRequest
from backend.tools import registry
from db.mongo import StorageError


class StopAfterAnalysis(Exception):
    """Stops the route once we have seen what the analysis received."""


def test_analysis_still_runs_when_tool_search_fails(monkeypatch, caplog):
    received = []

    def broken_search(*args, **kwargs):
        raise StorageError("MongoDB is down")

    async def run_now(func, *args, **kwargs):
        return func(*args, **kwargs)

    async def fake_analysis(*args, past_runs, **kwargs):
        received.append(past_runs)
        raise StopAfterAnalysis

    monkeypatch.setattr(registry.scenario_runs, "find_relevant_runs", broken_search)
    monkeypatch.setattr(scenario_routes, "run_in_threadpool", run_now)
    monkeypatch.setattr(scenario_routes, "analyze_scenario", fake_analysis)

    with pytest.raises(StopAfterAnalysis):
        asyncio.run(
            scenario_routes.analyze_scenario_route(
                ScenarioAnalysisRequest(scenario="A supplier is late."),
                database={},
                user={"id": "user-1", "username": "user"},
            )
        )

    assert received == [[]]
    assert "Research memory tool unavailable" in caplog.text
