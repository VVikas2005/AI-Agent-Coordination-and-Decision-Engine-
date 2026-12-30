from backend.tools import registry
from db.mongo import StorageError


TOOL_NAME = "search_approved_decisions"


def test_tool_selection_is_limited_to_research_agent() -> None:
    assert [tool.name for tool in registry.select_tools("research")] == [
        TOOL_NAME,
        "web_search",
    ]
    assert registry.select_tools("decision") == ()


def test_tool_search_uses_user_scope_and_logs_execution(monkeypatch, caplog) -> None:
    caplog.set_level("INFO", logger="backend.tools.registry")
    calls = []
    expected = [{"run_id": "RUN-1", "scenario": "A vendor delay"}]

    def fake_search(scenario, *, limit, user_id):
        calls.append((scenario, limit, user_id))
        return expected

    monkeypatch.setattr(registry.scenario_runs, "find_relevant_runs", fake_search)

    result = registry.call_tool(
        "research",
        TOOL_NAME,
        scenario=" A vendor delay ",
        user_id="user-1",
    )

    assert result.success is True
    assert result.data == expected
    assert calls == [("A vendor delay", 3, "user-1")]
    assert result.duration_ms >= 0
    assert "Agent tool completed" in caplog.text
    assert "tool=search_approved_decisions" in caplog.text
    assert "duration_ms=" in caplog.text


def test_tool_rejects_unauthorized_role_and_invalid_input(monkeypatch) -> None:
    calls = []

    def fake_search(*args, **kwargs):
        calls.append((args, kwargs))
        return []

    monkeypatch.setattr(registry.scenario_runs, "find_relevant_runs", fake_search)

    unauthorized = registry.call_tool(
        "decision",
        TOOL_NAME,
        scenario="A vendor delay",
        user_id="user-1",
    )
    invalid = registry.call_tool(
        "research",
        TOOL_NAME,
        scenario=" ",
        user_id="user-1",
    )

    assert not unauthorized.success
    assert unauthorized.error == "Agent is not authorized for this tool."
    assert not invalid.success
    assert invalid.error == "Invalid scenario input."
    assert calls == []


def test_tool_rejects_unknown_name_and_agent() -> None:
    unknown_tool = registry.call_tool("research", "not-a-tool")
    unknown_agent = registry.call_tool("not-an-agent", TOOL_NAME)

    assert not unknown_tool.success
    assert unknown_tool.tool_name == "unknown"
    assert unknown_tool.error == "Unknown tool."
    assert not unknown_agent.success
    assert unknown_agent.tool_name == "unknown"
    assert unknown_agent.error == "Unknown agent."


def test_storage_failure_is_reported_without_leaking_details(monkeypatch) -> None:
    def unavailable(*args, **kwargs):
        raise StorageError("mongodb password=secret")

    monkeypatch.setattr(registry.scenario_runs, "find_relevant_runs", unavailable)

    result = registry.call_tool(
        "research",
        TOOL_NAME,
        scenario="A vendor delay",
        user_id="user-1",
    )

    assert not result.success
    assert result.error == "Approved decision search is temporarily unavailable."
    assert "secret" not in result.error


def test_invalid_tool_output_is_not_reported_as_success(monkeypatch) -> None:
    monkeypatch.setattr(
        registry.scenario_runs,
        "find_relevant_runs",
        lambda *args, **kwargs: None,
    )

    result = registry.call_tool(
        "research",
        TOOL_NAME,
        scenario="A vendor delay",
        user_id="user-1",
    )

    assert not result.success
    assert result.error == "Tool returned invalid data."
