"""Parallel follow-ups, conditional paths, deadlines, retries and duplicate guard.

The model is replaced by a test double; the orchestration code is the real one.
"""
import asyncio
import json
import os
import urllib.error
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from backend.api.routes import scenarios as routes
from backend.api.schemas.scenarios import ScenarioAnalysisRequest
from backend.llm.ollama_client import OllamaUnavailable
from backend.tests.test_scenario_analysis import FakeChatClient
from backend.workflow import orchestration, progress
from backend.workflow.scenario_analysis import analyze_scenario
from db.repository import scenario_runs, tool_executions

SCENARIO = "A supplier may miss next month's deliveries."


class GapClient(FakeChatClient):
    """Research reports a critical gap and an unverified claim, so both branches run."""

    def __init__(self, follow_up=None) -> None:
        super().__init__()
        self.log: list[str] = []
        self.started = 0
        self.both = asyncio.Event()
        self.follow_up = follow_up

    async def chat(self, *, system_prompt, user_prompt, num_predict):
        if "FOLLOW-UP TASK" in user_prompt:
            kind = "verify" if "against the scenario text only" in user_prompt else "gaps"
            self.log.append(f"start {kind}")
            self.started += 1
            if self.started == 2:
                self.both.set()
            # Only passes if the other follow-up is in flight at the same time.
            await asyncio.wait_for(self.both.wait(), 2)
            if self.follow_up:
                await self.follow_up(kind)
            self.log.append(f"end {kind}")
            if kind == "gaps":
                return json.dumps({"research_findings": [{"finding": "No ETA is stated"}]})
            return json.dumps({"contradictions": [], "verification_actions": ["Ask the supplier"]})
        if "Research Agent" in system_prompt:
            return json.dumps({
                "known_evidence": ["Supplier may miss deliveries."],
                "missing_information": [{"item": "ETA", "priority": "critical"}],
                "unverified_claims": ["A backup exists"],
            })
        if "Analysis Agent" in system_prompt:
            self.log.append("analysis")
            assert "No ETA is stated" in user_prompt  # merged before the dependent step
        return await super().chat(system_prompt=system_prompt, user_prompt=user_prompt, num_predict=num_predict)


def test_follow_ups_run_concurrently_and_merge_before_analysis():
    client = GapClient()
    result = asyncio.run(analyze_scenario(SCENARIO, client))

    assert set(client.log[:2]) == {"start gaps", "start verify"}
    assert client.log.index("analysis") > max(client.log.index("end gaps"), client.log.index("end verify"))
    assert {t["id"] for t in result.workflow["tasks"]} == {"followup_research", "verification"}
    assert all(t["status"] == "completed" for t in result.workflow["tasks"])
    assert set(result.workflow["outputs"]) == {"research_initial", "followup_research", "verification"}
    assert len(result.agents) == 5
    assert scenario_runs._workflow_summary(result.workflow)["parallel_groups"] == 1
    analysis_start = next(e for e in result.workflow["events"] if e["type"] == "started" and e["node"] == "analysis")
    assert set(analysis_start["from"]) == {"planning", "research", "followup_research", "verification"}


def test_parallel_limit_of_one_runs_in_turn_and_is_not_reported_as_parallel(monkeypatch):
    monkeypatch.setenv("WORKFLOW_MAX_PARALLEL", "1")
    client = GapClient()
    client.both.set()
    result = asyncio.run(analyze_scenario(SCENARIO, client))
    assert [entry.split()[0] for entry in client.log[:4]] == ["start", "end", "start", "end"]
    assert scenario_runs._workflow_summary(result.workflow)["parallel_groups"] == 0


def test_branches_are_skipped_when_research_does_not_call_for_them():
    client = FakeChatClient()
    result = asyncio.run(analyze_scenario(SCENARIO, client))
    assert len(client.calls) == 5
    assert result.workflow["tasks"] == []
    assert result.workflow["conditions"]["followup_research"]["met"] is False
    assert result.workflow["conditions"]["verification"]["met"] is False
    assert result.workflow["conditions"]["human_review"]["met"] is result.requires_approval


def test_failed_follow_up_keeps_the_other_result_and_requires_review():
    async def fail_verification(kind):
        if kind == "verify":
            raise RuntimeError("boom")

    result = asyncio.run(analyze_scenario(SCENARIO, GapClient(fail_verification)))
    tasks = {t["id"]: t for t in result.workflow["tasks"]}
    assert tasks["verification"]["status"] == "error"
    assert tasks["followup_research"]["status"] == "completed"
    assert result.requires_approval
    assert "follow-up check did not complete (Verification)" in result.approval_reason
    assert all(a.status == "completed" for a in result.agents)


def test_step_deadline_stops_the_run_without_a_second_attempt(monkeypatch):
    monkeypatch.setattr(orchestration, "task_timeout_seconds", lambda: 0.05)

    class Slow(FakeChatClient):
        attempts = 0

        async def chat(self, **kwargs):
            self.attempts += 1
            await asyncio.sleep(1)

    client = Slow()
    with pytest.raises(orchestration.AgentTimeout):
        asyncio.run(analyze_scenario(SCENARIO, client))
    assert client.attempts == 1


def _unavailable(reason):
    error = OllamaUnavailable("down")
    error.__cause__ = urllib.error.URLError(reason)
    return error


@pytest.mark.parametrize("reason, attempts", [(ConnectionRefusedError(), 2), (TimeoutError(), 1)])
def test_only_a_request_that_never_reached_the_model_is_retried(reason, attempts):
    class Flaky(FakeChatClient):
        attempts = 0

        async def chat(self, **kwargs):
            self.attempts += 1
            if self.attempts == 1:
                raise _unavailable(reason)
            return await super().chat(**kwargs)

    client = Flaky()
    if attempts == 1:
        with pytest.raises(OllamaUnavailable):
            asyncio.run(analyze_scenario(SCENARIO, client))
        assert client.attempts == 1
    else:
        result = asyncio.run(analyze_scenario(SCENARIO, client))
        assert client.attempts == 6
        assert result.workflow["agents"][0]["retries"]


def test_same_request_id_cannot_run_twice_at_once(monkeypatch):
    calls = []

    async def fake_run(request, database, user):
        calls.append(request.request_id)
        await asyncio.sleep(0.05)
        return "done"

    monkeypatch.setattr(routes, "_analyze_and_save", fake_run)
    request = ScenarioAnalysisRequest(scenario=SCENARIO, request_id="req-1")

    async def both():
        return await asyncio.gather(
            *(routes.analyze_scenario_route(request, database=None, user={"id": "u"}) for _ in range(2)),
            return_exceptions=True,
        )

    first, second = asyncio.run(both())
    assert first == "done" and calls == ["req-1"]
    assert isinstance(second, HTTPException) and second.status_code == 409
    assert not routes._in_flight


def test_concurrent_tasks_are_not_recorded_as_retries_of_each_other(monkeypatch):
    updates, inserted = [], []

    class Collection:
        def insert_one(self, doc):
            inserted.append(doc)

        def update_one(self, query, change):
            updates.append(change["$set"].get("status"))

    monkeypatch.setattr(tool_executions, "get_collection", lambda _name: Collection())

    async def task():
        tool_executions.fork_agent("Research Agent")
        with tool_executions.call("language_model", "model", {}):
            await asyncio.sleep(0.01)

    async def main():
        tool_executions.begin("u")
        tool_executions.set_agent("Research Agent")
        with tool_executions.call("language_model", "model", {}):
            pass
        await asyncio.gather(task(), task())

    asyncio.run(main())
    assert len(inserted) == 3 and "retried" not in updates


def test_unapproved_runs_do_not_expose_the_workflow_trace():
    document = {"review_status": "pending_review", "workflow": {"outputs": {"verification": "draft"}},
                "workflow_summary": {"retries": 1}}
    cleaned = scenario_runs._sanitize_run_for_user(document)
    assert cleaned["workflow"] == {} and cleaned["workflow_summary"] == {}
    review = {"_id": "1", "status": "pending_review", "scenario": "s", "model": "m",
              "final_recommendation": None, "workflow": document["workflow"]}
    assert routes._scenario_response(review).workflow == {}


def test_live_progress_never_contains_outputs():
    progress.track("u", "live-1")
    asyncio.run(analyze_scenario(SCENARIO, GapClient()))
    snapshot = json.dumps(progress.snapshot("u", "live-1"))
    assert "No ETA is stated" not in snapshot and "outputs" not in snapshot


@pytest.fixture
def mongo(monkeypatch):
    """A throwaway database on a real MongoDB server; skipped when none is running."""
    client = MongoClient(os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017"),
                         serverSelectionTimeoutMS=500)
    try:
        client.admin.command("ping")
    except PyMongoError:
        pytest.skip("MongoDB is not running")
    db = client[f"progress_test_{uuid4().hex[:8]}"]
    monkeypatch.setattr(scenario_runs, "get_collection", lambda name: db[name])
    progress._runs.clear()
    yield db
    progress._runs.clear()
    client.drop_database(db.name)


def _execute(request_id, client, end="completed"):
    async def main():
        await progress.open_execution("u", request_id, SCENARIO)
        await analyze_scenario(SCENARIO, client)
        progress.close(end, run_id="RUN-1")
        await progress.flush()

    asyncio.run(main())


def test_execution_and_outputs_survive_a_restart(mongo):
    _execute("persisted", GapClient())
    progress._runs.clear()  # what a restarted process has in memory

    stored = progress.snapshot("u", "persisted", include_outputs=True)
    assert stored["status"] == "completed"
    assert stored["events"][0]["type"] == "run_started" and stored["events"][-1]["type"] == "run_completed"
    assert {"followup_research", "verification"} <= set(stored["outputs"])
    assert progress.snapshot("u", "RUN-1")["events"] == stored["events"]
    assert "outputs" not in progress.snapshot("u", "persisted")
    assert progress.snapshot("someone-else", "persisted")["agents"] == []


def test_orphaned_execution_is_reported_as_interrupted(mongo):
    scenario_runs.claim_execution("u", "orphan")
    scenario_runs.save_execution_state("u", "orphan", 1, {
        "status": "running", "conditions": {}, "events": [],
        "agents": {"planning": {"id": "planning", "status": "running"}}})
    with pytest.raises(scenario_runs.ExecutionBusy):
        scenario_runs.claim_execution("u", "orphan")

    mongo[scenario_runs.EXECUTIONS].update_one(
        {}, {"$set": {"heartbeat_at": datetime.now(timezone.utc) - timedelta(minutes=5)}})
    found = progress.snapshot("u", "orphan")
    assert found["status"] == "interrupted" and found["agents"][0]["status"] == "error"
    assert [e["type"] for e in found["events"]] == ["failed", "run_interrupted"]
    assert scenario_runs.claim_execution("u", "orphan")[0] == 2
