import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.api.routes import scenarios
from backend.api.schemas.scenarios import (
    AgentAnalysisResponse,
    ScenarioAnalysisRequest,
    ScenarioAnalysisResponse,
)


@pytest.mark.asyncio
async def test_analyze_route_matches_analyze_scenario_signature(monkeypatch):
    """The route must pass only arguments accepted by analyze_scenario()."""
    monkeypatch.setattr(scenarios, "select_tools", lambda role: [])
    monkeypatch.setattr(scenarios, "_IN_FLIGHT", {})
    monkeypatch.setattr(scenarios, "_IN_FLIGHT_BY_REQUEST", {})
    monkeypatch.setattr(scenarios, "_sync_budget_seconds", lambda: 0.03)
    monkeypatch.setattr(
        scenarios.scenario_runs,
        "save_scenario_run",
        lambda analysis, **kwargs: dict(analysis.model_dump()),
    )
    async def _threadpool(func, *args, **kwargs):
        return func(*args, **kwargs)

    monkeypatch.setattr(scenarios, "run_in_threadpool", _threadpool)
    calls = []

    async def fake_analyze_scenario(scenario, client, past_runs=None):
        calls.append((scenario, client, past_runs))
        raise RuntimeError("analysis reached")

    monkeypatch.setattr(scenarios, "analyze_scenario", fake_analyze_scenario)

    request = ScenarioAnalysisRequest(scenario="A supplier is three weeks late.")
    user = {"id": "user-1", "username": "Admin"}
    database = {"scenario_reviews": _FakeReviewCollection()}
    response = await scenarios.analyze_scenario_route(
        request,
        database=database,
        user=user,
    )

    assert len(calls) == 1
    scenario_arg, client_arg, past_runs_arg = calls[0]
    assert scenario_arg == request.scenario
    assert client_arg is scenarios.ollama_client
    assert past_runs_arg == []
    assert response.status == "pending_review"
    assert response.model == "inference-unavailable"


class _FakeReviewCollection:
    def __init__(self) -> None:
        self.docs: dict = {}

    def insert_one(self, document):
        key = document["_id"]
        if key in self.docs:
            from pymongo.errors import DuplicateKeyError

            raise DuplicateKeyError("duplicate")
        self.docs[key] = dict(document)
        return SimpleNamespace(inserted_id=key)

    def find_one(self, query):
        for doc in self.docs.values():
            if all(doc.get(k) == v for k, v in query.items()):
                return dict(doc)
        return None

    def delete_one(self, query):
        self.docs.pop(query.get("_id"), None)


def _completed_analysis(scenario: str) -> ScenarioAnalysisResponse:
    return ScenarioAnalysisResponse(
        scenario=scenario,
        model="qwen2.5:1.5b",
        recommendation="Confirm supplier ETA before booking express freight.",
        agents=[
            AgentAnalysisResponse(
                id="planning",
                name="Planning Agent",
                focus="Scenario framing",
                analysis="ok",
            )
        ],
        requires_approval=True,
        approval_reason="Supplier spend needs administrator review.",
    )


def _setup_slow_route(monkeypatch, delay_seconds: float = 0.25):
    monkeypatch.setattr(scenarios, "_IN_FLIGHT", {})
    monkeypatch.setattr(scenarios, "_IN_FLIGHT_BY_REQUEST", {})
    monkeypatch.setattr(scenarios, "_sync_budget_seconds", lambda: 0.03)
    monkeypatch.setattr(scenarios, "select_tools", lambda role: [])
    monkeypatch.setattr(
        scenarios.scenario_runs, "find_exact_scenario_run", lambda *a, **k: None
    )
    saved_runs = []
    monkeypatch.setattr(
        scenarios.scenario_runs,
        "save_scenario_run",
        lambda analysis, **kwargs: saved_runs.append((analysis, kwargs)),
    )

    async def _threadpool(func, *args, **kwargs):
        return func(*args, **kwargs)

    monkeypatch.setattr(scenarios, "run_in_threadpool", _threadpool)

    calls = []

    async def fake_analyze(scenario, client, past_runs=None):
        calls.append(scenario)
        await asyncio.sleep(delay_seconds)
        return _completed_analysis(scenario)

    monkeypatch.setattr(scenarios, "analyze_scenario", fake_analyze)
    collection = _FakeReviewCollection()
    database = {"scenario_reviews": collection}
    user = {"id": "user-1", "username": "kavya"}
    return database, collection, saved_runs, calls, user


@pytest.mark.asyncio
async def test_slow_run_continues_in_background_and_is_pollable(monkeypatch):
    database, collection, saved_runs, calls, user = _setup_slow_route(monkeypatch)
    request = ScenarioAnalysisRequest(
        scenario="Supplier delivery slips by 12 days and stock lasts 8 days.",
        request_id="req-slow-1",
    )

    first = await scenarios.analyze_scenario_route(request, database=database, user=user)
    assert first.status == "running"
    assert first.id in scenarios._IN_FLIGHT

    running_view = scenarios.get_scenario_result(first.id, database=database, user=user)
    assert running_view.status == "running"

    other_user = {"id": "user-2", "username": "other"}
    with pytest.raises(HTTPException) as not_found:
        scenarios.get_scenario_result(first.id, database=database, user=other_user)
    assert not_found.value.status_code == 404

    task = scenarios._IN_FLIGHT[first.id]["task"]
    await asyncio.wait_for(task, timeout=5)
    await asyncio.sleep(0)  # let done_callback cleanup run

    assert calls == [request.scenario]
    assert len(collection.docs) == 1
    assert len(saved_runs) == 1

    finished = scenarios.get_scenario_result(first.id, database=database, user=user)
    assert finished.status == "pending_review"
    replay = await scenarios.analyze_scenario_route(request, database=database, user=user)
    assert replay.id == first.id
    assert calls == [request.scenario]


@pytest.mark.asyncio
async def test_identical_scenarios_with_different_request_ids_create_separate_runs(monkeypatch):
    database, collection, saved_runs, calls, user = _setup_slow_route(
        monkeypatch, delay_seconds=0.3
    )
    scenario_text = "Two warehouses need the same delivery route decision."

    first = await scenarios.analyze_scenario_route(
        ScenarioAnalysisRequest(scenario=scenario_text, request_id="req-identical-1"),
        database=database,
        user=user,
    )
    second = await scenarios.analyze_scenario_route(
        ScenarioAnalysisRequest(scenario=scenario_text, request_id="req-identical-2"),
        database=database,
        user=user,
    )

    first_task = scenarios._IN_FLIGHT[first.id]["task"]
    second_task = scenarios._IN_FLIGHT[second.id]["task"]
    await asyncio.gather(first_task, second_task)
    await asyncio.sleep(0)

    assert first.id != second.id
    assert calls.count(scenario_text) == 2
    assert len(collection.docs) == 2
    assert len(saved_runs) == 2


@pytest.mark.asyncio
async def test_duplicate_request_id_while_running_reuses_inflight_task(monkeypatch):
    database, collection, saved_runs, calls, user = _setup_slow_route(
        monkeypatch, delay_seconds=0.3
    )
    request = ScenarioAnalysisRequest(
        scenario="Packaging line breakdown delays shipments by 5 days.",
        request_id="req-dup-1",
    )

    first = await scenarios.analyze_scenario_route(request, database=database, user=user)
    second = await scenarios.analyze_scenario_route(request, database=database, user=user)

    assert first.status == "running"
    assert second.status == "running"
    assert second.id == first.id
    assert second.run_id == first.run_id

    task = scenarios._IN_FLIGHT[first.id]["task"]
    await asyncio.wait_for(task, timeout=5)
    await asyncio.sleep(0)

    assert calls == [request.scenario]
    assert len(collection.docs) == 1
    assert len(saved_runs) == 1
