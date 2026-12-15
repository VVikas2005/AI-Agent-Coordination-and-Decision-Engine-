from backend.scenario_cache import is_shareable_scenario, scenario_cache_key


def test_scenario_cache_key_normalizes_case_and_whitespace() -> None:
    assert scenario_cache_key("How to track an order", "Model-A") == scenario_cache_key(
        "  HOW   TO TRACK AN ORDER  ", "model-a"
    )


def test_scenario_cache_key_is_model_specific() -> None:
    assert scenario_cache_key("How to track an order", "model-a") != scenario_cache_key(
        "How to track an order", "model-b"
    )


def test_generic_instruction_scenario_can_be_shared() -> None:
    assert is_shareable_scenario(
        "A customer asks how to track an order. The tracking link is under Orders."
    )
    assert is_shareable_scenario(
        "What steps can someone follow to update an account profile picture?"
    )


def test_personal_or_high_risk_scenarios_are_not_shared() -> None:
    assert not is_shareable_scenario(
        "A customer asks how to track order ORD-123."
    )
    assert not is_shareable_scenario(
        "I need help finding the tracking page for my order."
    )
    assert not is_shareable_scenario(
        "A customer asks how to handle a suspected fraudulent transaction."
    )
