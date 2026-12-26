import pytest

from backend.tools import registry


TOOL_NAME = "search_approved_decisions"


@pytest.fixture(autouse=True)
def fake_search(monkeypatch):
    # Replace the real database search, so no database is needed.
    monkeypatch.setattr(
        registry.scenario_runs, "find_relevant_runs", lambda *a, **k: []
    )


def search(**arguments):
    return registry.call_tool("research", TOOL_NAME, **arguments)


@pytest.mark.parametrize(
    "arguments",
    [
        {"scenario": "Delay"},
        {"user_id": "user-1"},
        {"scenario": "Delay", "user_id": "user-1", "limit": 100},
    ],
)
def test_rejects_wrong_arguments(arguments):
    assert search(**arguments).error == "Invalid tool arguments."


@pytest.mark.parametrize("scenario", [None, 123, "x" * 12_001])
def test_rejects_bad_scenario(scenario):
    result = search(scenario=scenario, user_id="user-1")
    assert result.error == "Invalid scenario input."


@pytest.mark.parametrize("user_id", [None, "  ", "u" * 129])
def test_rejects_bad_user_id(user_id):
    result = search(scenario="Delay", user_id=user_id)
    assert result.error == "Invalid user scope."


def test_accepts_longest_allowed_input():
    assert search(scenario="x" * 12_000, user_id="u" * 128).success


def test_rejects_results_that_are_not_dictionaries(monkeypatch):
    monkeypatch.setattr(
        registry.scenario_runs, "find_relevant_runs", lambda *a, **k: ["bad"]
    )
    result = search(scenario="Delay", user_id="user-1")
    assert result.error == "Tool returned invalid data."