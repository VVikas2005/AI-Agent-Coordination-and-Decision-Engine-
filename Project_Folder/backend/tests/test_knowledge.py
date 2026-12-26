import pytest

from backend.tools import registry


def run(query, agent="analysis"):
    return registry.call_tool(agent, "search_knowledge_base", query=query)


def test_finds_matching_sample_note():
    result = run("Our supplier has a delay")
    assert result.data[0]["title"] == "Supplier delay"
    assert result.data[0]["sample"] is True


def test_no_match_gives_empty_list():
    result = run("weather tomorrow")
    assert result.success
    assert result.data == []


@pytest.mark.parametrize("query", [None, "  ", "x" * 501])
def test_bad_query_is_refused(query):
    assert not run(query).success


def test_other_agents_are_refused():
    assert run("delay", "decision").error == "Agent is not authorized for this tool."
