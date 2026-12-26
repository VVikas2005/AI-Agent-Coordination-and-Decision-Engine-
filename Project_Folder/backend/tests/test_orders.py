import pytest

from backend.tools import registry


def run(order_id, agent="response"):
    return registry.call_tool(agent, "get_order_status", order_id=order_id)


def test_returns_order_marked_as_simulated():
    result = run(" ord-1002 ")
    assert result.data == {"order_id": "ORD-1002", "status": "delayed", "simulated": True}


@pytest.mark.parametrize("order_id", [None, "", "1002", "ORD-12", "ORD-9999"])
def test_bad_or_unknown_order_is_refused(order_id):
    assert not run(order_id).success


def test_other_agents_are_refused():
    assert run("ORD-1001", "research").error == "Agent is not authorized for this tool."
