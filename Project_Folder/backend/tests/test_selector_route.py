import asyncio

import pytest

from backend.api.routes import scenarios as scenario_routes
from backend.api.schemas.scenarios import ScenarioAnalysisRequest


class StopAfterSelection(Exception):
    """Stops the route before any AI call."""


def test_route_runs_selected_order_tool(monkeypatch, caplog):
    caplog.set_level("INFO")

    async def run_now(func, *args, **kwargs):
        return func(*args, **kwargs)

    async def stop(*args, **kwargs):
        raise StopAfterSelection

    monkeypatch.setattr(scenario_routes, "run_in_threadpool", run_now)
    monkeypatch.setattr(scenario_routes, "select_tools", lambda agent: ())
    monkeypatch.setattr(scenario_routes, "analyze_scenario", stop)

    with pytest.raises(StopAfterSelection):
        asyncio.run(
            scenario_routes.analyze_scenario_route(
                ScenarioAnalysisRequest(scenario="Order ORD-1002 is late."),
                database={},
                user={"id": "user-1", "username": "user"},
            )
        )

    assert "Selected tool ran: tool=get_order_status success=True" in caplog.text
