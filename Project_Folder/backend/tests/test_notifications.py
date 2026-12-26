import pytest

from backend.tools import registry


def run(recipient="manager", message="Order is delayed.", agent="response"):
    return registry.call_tool(
        agent, "send_notification", recipient=recipient, message=message
    )


def test_notification_is_only_simulated():
    assert run().data == {
        "recipient": "manager",
        "status": "simulated",
        "simulated": True,
    }


@pytest.mark.parametrize(
    "bad", [{"recipient": "someone"}, {"message": " "}, {"message": "x" * 501}]
)
def test_bad_input_is_refused(bad):
    assert not run(**bad).success


def test_message_is_not_logged(caplog):
    caplog.set_level("INFO")
    run(message="private-detail")
    assert "private-detail" not in caplog.text


def test_other_agents_are_refused():
    assert run(agent="research").error == "Agent is not authorized for this tool."
