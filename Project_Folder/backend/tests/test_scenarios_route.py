import pytest

from backend.api.routes import scenarios
from backend.api.schemas.scenarios import ScenarioAnalysisRequest


@pytest.mark.asyncio
async def test_analyze_route_matches_analyze_scenario_signature(monkeypatch):
    """The route must pass only arguments accepted by analyze_scenario()."""
    monkeypatch.setattr(scenarios, "select_tools", lambda role: [])
    calls = []

    async def fake_analyze_scenario(scenario, client, past_runs=None):
        calls.append((scenario, client, past_runs))
        raise RuntimeError("analysis reached")

    monkeypatch.setattr(scenarios, "analyze_scenario", fake_analyze_scenario)

    request = ScenarioAnalysisRequest(scenario="A supplier is three weeks late.")
    user = {"id": "user-1", "username": "Admin"}

    with pytest.raises(RuntimeError, match="analysis reached"):
        await scenarios.analyze_scenario_route(request, database={}, user=user)

    assert len(calls) == 1
    scenario_arg, client_arg, past_runs_arg = calls[0]
    assert scenario_arg == request.scenario
    assert client_arg is scenarios.ollama_client
    assert past_runs_arg == []
