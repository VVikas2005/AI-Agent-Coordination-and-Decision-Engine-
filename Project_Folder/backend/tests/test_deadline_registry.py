from backend.tools import registry

ARGS = {"start_date": "2026-12-26", "duration_days": 3, "deadline": "2026-12-31"}


def test_analysis_agent_can_check_deadline():
    result = registry.call_tool("analysis", "check_deadline", **ARGS)
    assert result.success
    assert result.data["days_spare"] == 2


def test_other_agents_cannot_check_deadline():
    result = registry.call_tool("research", "check_deadline", **ARGS)
    assert result.error == "Agent is not authorized for this tool."


def test_missing_arguments_are_refused():
    result = registry.call_tool("analysis", "check_deadline")
    assert result.error == "Invalid tool arguments."
