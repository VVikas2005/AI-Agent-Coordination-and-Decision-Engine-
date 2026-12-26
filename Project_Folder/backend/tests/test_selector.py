from backend.tools.selector import select_and_run


def test_runs_order_tool_for_mentioned_order():
    results = select_and_run("Customer says ord-1002 is late.")
    assert [result.data["status"] for result in results] == ["delayed"]


def test_no_order_means_no_tool_call():
    assert select_and_run("A supplier is late.") == []
    assert select_and_run(None) == []


def test_repeated_ids_run_once():
    assert len(select_and_run("ORD-1001 and ord-1001")) == 1


def test_number_of_calls_is_limited():
    assert len(select_and_run("ORD-1001 ORD-1002 ORD-1003 ORD-1004")) == 3


def test_unknown_order_is_reported_as_failure():
    result = select_and_run("Where is ORD-9999?")[0]
    assert not result.success
