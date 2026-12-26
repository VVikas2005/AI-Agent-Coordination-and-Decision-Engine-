import pytest

from backend.tools import registry


def run(cost, budget, agent="analysis"):
    return registry.call_tool(agent, "check_budget", cost=cost, budget=budget)


@pytest.mark.parametrize(
    "cost, within, remaining", [(80, True, 20), (100, True, 0), (120, False, -20)]
)
def test_compares_cost_with_budget(cost, within, remaining):
    result = run(cost, 100)
    assert result.success
    assert result.data == {"within_budget": within, "remaining": remaining}


@pytest.mark.parametrize("bad", [-1, None, "100", True, float("nan"), float("inf")])
def test_bad_numbers_are_refused(bad):
    assert not run(bad, 100).success
    assert not run(100, bad).success


def test_other_agents_are_refused():
    assert run(1, 2, agent="research").error == "Agent is not authorized for this tool."
