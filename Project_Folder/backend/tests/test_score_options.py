import pytest

from backend.tools import registry

OPTIONS = [{"name": "Wait"}, {"name": "Switch supplier"}]


def run(agent="analysis", options=OPTIONS, criteria=(), constraints=None):
    return registry.call_tool(
        agent,
        "score_options",
        options=options,
        criteria=list(criteria),
        constraints={} if constraints is None else constraints,
    )


def test_ranks_every_option():
    result = run()
    assert result.success
    assert {row["name"] for row in result.data["rows"]} == {"Wait", "Switch supplier"}


def test_other_agents_are_refused():
    assert run(agent="research").error == "Agent is not authorized for this tool."


@pytest.mark.parametrize("options", [[], None, [{}], ["Wait"], [{"name": "A"}] * 11])
def test_bad_options_are_refused(options):
    assert not run(options=options).success
