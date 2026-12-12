"""Unit tests for the Tool Developer layer. No real database is used."""

from unittest.mock import DEFAULT, patch

import pytest
import json
import logging

from app.common.exceptions import ApprovalRequired, RuleViolation, ToolError
from app.monitoring import logging_config as lc
from app.tools.tool_wrapper import safe_tool

from app.schemas.common import ToolResponse
from app.tools import finance_escalation as fin
from app.tools import notification as note
from app.tools import order_api, payment_api, registry
from datetime import timedelta
from db.models import DuplicateRecordError, to_iso, utc_now

ORD = "app.tools.order_api"
PAY = "app.tools.payment_api"
FIN = "app.tools.finance_escalation"
NOTE = "app.tools.notification"
def delivered(days_ago=2):
    """ISO timestamp for a delivery N days ago."""
    return to_iso(utc_now() - timedelta(days=days_ago))


# ---------------------------------------------------------------- fixtures
@pytest.fixture
def order_repo():
    with patch(f"{ORD}.order_repository") as repo:
        yield repo


@pytest.fixture
def pay_repos():
    with patch.multiple(
        PAY,
        payment_repository=DEFAULT,
        order_repository=DEFAULT,
        approval_repository=DEFAULT,
        customer_repository=DEFAULT,
    ) as mocks:
        mocks["customer_repository"].get_customer.return_value = {"abuse_flag": False}
        mocks["order_repository"].get_order.return_value = {
            "order_id": "ORD-1", "customer_id": "CUST-1",
        }
        yield mocks


@pytest.fixture
def fin_repos():
    with patch.multiple(FIN, workflow_repository=DEFAULT, approval_repository=DEFAULT) as m:
        yield m


@pytest.fixture
def note_repos():
    with patch.multiple(NOTE, customer_repository=DEFAULT, history_repository=DEFAULT) as m:
        yield m


def debited(amount=1499, status="Deducted"):
    return {"payment_id": "PAY-1", "order_id": "ORD-1", "amount": amount,
            "status": status, "currency": "INR"}


# ------------------------------------------------------------- order tools
def test_get_order_ok(order_repo):
    order_repo.get_order.return_value = {"order_id": "ORD-1"}
    result = order_api.get_order("ORD-1")
    assert result.success and result.data["order_id"] == "ORD-1"


def test_get_order_not_found(order_repo):
    order_repo.get_order.return_value = None
    result = order_api.get_order("ORD-1")
    assert not result.success and result.error == "Order not found."


def test_get_order_hides_internal_errors(order_repo):
    order_repo.get_order.side_effect = Exception("password=abc123")
    result = order_api.get_order("ORD-1")
    assert not result.success and "abc123" not in result.error


@pytest.mark.parametrize("bad", ["", 123, None, "x; drop", {"$ne": ""}])
def test_get_order_rejects_bad_ids(bad):
    assert not order_api.get_order(bad).success


def test_replacement_created(order_repo):
    original = {"order_id": "ORD-1", "customer_id": "CUST-1", "status": "Delivered",
                "delivered_at": delivered(), "amount": 999, "items": [{"name": "Earbuds"}]}
    order_repo.get_order.side_effect = [original, None]
    order_repo.store_order.return_value = {"order_id": "REP-ORD-1"}
    result = order_api.create_replacement_order("ORD-1")
    assert result.success and result.data["created"] is True
    assert order_repo.store_order.call_args.args[0]["order_id"] == "REP-ORD-1"


def test_replacement_not_duplicated(order_repo):
    original = {"order_id": "ORD-1", "customer_id": "CUST-1", "status": "Delivered"}
    order_repo.get_order.side_effect = [original, {"order_id": "REP-ORD-1"}]
    result = order_api.create_replacement_order("ORD-1")
    assert result.success and result.data["created"] is False
    order_repo.store_order.assert_not_called()


def test_replacement_race_condition(order_repo):
    original = {"order_id": "ORD-1", "customer_id": "CUST-1", "status": "Delivered",
                "delivered_at": delivered()}
    order_repo.get_order.side_effect = [original, None, {"order_id": "REP-ORD-1"}]
    order_repo.store_order.side_effect = DuplicateRecordError("dup")
    result = order_api.create_replacement_order("ORD-1")
    assert result.success and result.data["created"] is False


def test_replacement_wrong_status(order_repo):
    original = {"order_id": "ORD-1", "customer_id": "CUST-1", "status": "Failed"}
    order_repo.get_order.side_effect = [original, None]
    assert not order_api.create_replacement_order("ORD-1").success
    order_repo.store_order.assert_not_called()


def test_pickup_booked(order_repo):
    order_repo.get_order.return_value = {"order_id": "ORD-1", "status": "Delivered",
                                         "delivered_at": delivered(), "status_history": []}
    order_repo.update_order_status.return_value = {"status": "pickup_booked"}
    result = order_api.book_courier_pickup("ORD-1")
    assert result.success and result.data["booked"] is True
    assert result.data["simulated"] is True

def test_pickup_not_duplicated(order_repo):
    order_repo.get_order.return_value = {
        "order_id": "ORD-1", "status": "pickup_booked",
        "status_history": [{"note": "PICKUP-ORD-1"}]}
    result = order_api.book_courier_pickup("ORD-1")
    assert result.success and result.data["booked"] is False
    order_repo.update_order_status.assert_not_called()


def test_pickup_wrong_status(order_repo):
    order_repo.get_order.return_value = {"order_id": "ORD-1", "status": "Failed",
                                         "status_history": []}
    assert not order_api.book_courier_pickup("ORD-1").success

def test_replacement_blocked_after_return_window(order_repo):
    original = {"order_id": "ORD-1", "customer_id": "CUST-1", "status": "Delivered",
                "delivered_at": delivered(10)}
    order_repo.get_order.side_effect = [original, None]
    result = order_api.create_replacement_order("ORD-1")
    assert not result.success and "return window" in result.error
    order_repo.store_order.assert_not_called()


def test_replacement_on_day_7_is_allowed(order_repo):
    original = {"order_id": "ORD-1", "customer_id": "CUST-1", "status": "Delivered",
                "delivered_at": delivered(7)}
    order_repo.get_order.side_effect = [original, None]
    order_repo.store_order.return_value = {"order_id": "REP-ORD-1"}
    assert order_api.create_replacement_order("ORD-1").success


def test_replacement_needs_delivery_date(order_repo):
    original = {"order_id": "ORD-1", "customer_id": "CUST-1", "status": "Delivered"}
    order_repo.get_order.side_effect = [original, None]
    assert not order_api.create_replacement_order("ORD-1").success
    order_repo.store_order.assert_not_called()


def test_pickup_blocked_after_return_window(order_repo):
    order_repo.get_order.return_value = {"order_id": "ORD-1", "status": "Delivered",
                                         "delivered_at": delivered(10), "status_history": []}
    assert not order_api.book_courier_pickup("ORD-1").success
    order_repo.update_order_status.assert_not_called()


# ----------------------------------------------------------- payment tools
def test_payment_log_ok(pay_repos):
    pay_repos["payment_repository"].get_payments_for_order.return_value = [debited()]
    result = payment_api.get_payment_log("ORD-1")
    assert result.success and result.data["payments"][0]["amount"] == 1499


def test_payment_log_empty(pay_repos):
    pay_repos["payment_repository"].get_payments_for_order.return_value = []
    assert not payment_api.get_payment_log("ORD-1").success


def test_refund_ok(pay_repos):
    repo = pay_repos["payment_repository"]
    repo.get_payments_for_order.return_value = [debited(1499)]
    result = payment_api.process_refund("ORD-1", 1499)
    assert result.success and result.data["refunded"] is True
    assert repo.update_payment_status.call_args.args[:2] == ("PAY-1", "Refunded")


def test_refund_exactly_at_limit_is_allowed(pay_repos):
    pay_repos["payment_repository"].get_payments_for_order.return_value = [debited(2000)]
    assert payment_api.process_refund("ORD-1", 2000).success


def test_refund_more_than_debited_is_blocked(pay_repos):
    repo = pay_repos["payment_repository"]
    repo.get_payments_for_order.return_value = [debited(1499)]
    result = payment_api.process_refund("ORD-1", 1500)
    assert not result.success and "exceed" in result.error
    repo.update_payment_status.assert_not_called()


def test_refund_not_repeated(pay_repos):
    repo = pay_repos["payment_repository"]
    repo.get_payments_for_order.return_value = [debited(1499, status="Refunded")]
    result = payment_api.process_refund("ORD-1", 1499)
    assert result.success and result.data["refunded"] is False
    repo.update_payment_status.assert_not_called()


def test_refund_needs_finance_approval_above_limit(pay_repos):
    repo = pay_repos["payment_repository"]
    repo.get_payments_for_order.return_value = [debited(2500)]
    result = payment_api.process_refund("ORD-1", 2500)
    assert not result.success and "Finance approval" in result.error
    repo.update_payment_status.assert_not_called()


def test_refund_runs_with_approved_escalation(pay_repos):
    pay_repos["payment_repository"].get_payments_for_order.return_value = [debited(2500)]
    pay_repos["approval_repository"].get_approvals_for_run.return_value = [
        {"request_type": "finance_escalation", "details": {"order_id": "ORD-1"}}]
    assert payment_api.process_refund("ORD-1", 2500, run_id="RUN-1").success


def test_approval_for_another_order_is_not_accepted(pay_repos):
    pay_repos["payment_repository"].get_payments_for_order.return_value = [debited(2500)]
    pay_repos["approval_repository"].get_approvals_for_run.return_value = [
        {"request_type": "finance_escalation", "details": {"order_id": "ORD-9"}}]
    assert not payment_api.process_refund("ORD-1", 2500, run_id="RUN-1").success


def test_flagged_customer_needs_approval(pay_repos):
    pay_repos["customer_repository"].get_customer.return_value = {"abuse_flag": True}
    pay_repos["payment_repository"].get_payments_for_order.return_value = [debited(500)]
    assert not payment_api.process_refund("ORD-1", 500).success


def test_refund_without_debited_payment(pay_repos):
    pay_repos["payment_repository"].get_payments_for_order.return_value = [
        debited(1499, status="Failed")]
    assert not payment_api.process_refund("ORD-1", 1499).success


@pytest.mark.parametrize("bad", [-5, 0, True, "100", None, float("inf")])
def test_refund_rejects_bad_amounts(pay_repos, bad):
    assert not payment_api.process_refund("ORD-1", bad).success
    pay_repos["payment_repository"].update_payment_status.assert_not_called()


def test_retry_ok(pay_repos):
    pay_repos["order_repository"].get_order.return_value = {
        "order_id": "ORD-1", "status": "Failed", "status_history": []}
    pay_repos["payment_repository"].get_payments_for_order.return_value = []
    result = payment_api.retry_order("ORD-1")
    assert result.success and result.data["retried"] is True


def test_retry_blocked_when_money_was_debited(pay_repos):
    pay_repos["order_repository"].get_order.return_value = {
        "order_id": "ORD-1", "status": "Failed", "status_history": []}
    pay_repos["payment_repository"].get_payments_for_order.return_value = [debited()]
    assert not payment_api.retry_order("ORD-1").success


def test_retry_not_repeated(pay_repos):
    pay_repos["order_repository"].get_order.return_value = {
        "order_id": "ORD-1", "status": "retry_initiated",
        "status_history": [{"note": "RETRY-ORD-1"}]}
    result = payment_api.retry_order("ORD-1")
    assert result.success and result.data["retried"] is False
    pay_repos["order_repository"].update_order_status.assert_not_called()


def test_retry_only_failed_orders(pay_repos):
    pay_repos["order_repository"].get_order.return_value = {
        "order_id": "ORD-1", "status": "Delivered", "status_history": []}
    assert not payment_api.retry_order("ORD-1").success


# --------------------------------------------------------------- escalation
def test_escalation_created(fin_repos):
    fin_repos["workflow_repository"].get_workflow_run.return_value = {
        "run_id": "RUN-1", "customer_id": "CUST-1"}
    fin_repos["approval_repository"].get_approvals_for_run.return_value = []
    fin_repos["approval_repository"].create_approval_request.return_value = {
        "approval_id": "APR-1", "status": "pending"}
    result = fin.escalate_to_finance("RUN-1", "Amount above limit", order_id="ORD-1")
    assert result.success and result.data["created"] is True
    kwargs = fin_repos["approval_repository"].create_approval_request.call_args.kwargs
    assert kwargs["request_type"] == "finance_escalation"


def test_escalation_not_duplicated(fin_repos):
    fin_repos["workflow_repository"].get_workflow_run.return_value = {"run_id": "RUN-1"}
    fin_repos["approval_repository"].get_approvals_for_run.return_value = [{
        "approval_id": "APR-1", "status": "pending", "request_type": "finance_escalation",
        "details": {"reason": "Amount above limit", "order_id": None}}]
    result = fin.escalate_to_finance("RUN-1", "Amount above limit")
    assert result.success and result.data["created"] is False
    fin_repos["approval_repository"].create_approval_request.assert_not_called()


def test_escalation_unknown_run(fin_repos):
    fin_repos["workflow_repository"].get_workflow_run.return_value = None
    assert not fin.escalate_to_finance("RUN-1", "reason").success


def test_escalation_needs_reason(fin_repos):
    assert not fin.escalate_to_finance("RUN-1", "  ").success


# ------------------------------------------------------------- notification
def test_notification_sent(note_repos):
    note_repos["customer_repository"].get_customer.return_value = {"customer_id": "CUST-1"}
    note_repos["history_repository"].get_customer_history.return_value = []
    note_repos["history_repository"].add_history_event.return_value = {"event_id": "EVT-1"}
    result = note.send_notification("CUST-1", "All done", run_id="RUN-1")
    assert result.success and result.data["sent"] is True and result.data["simulated"] is True


def test_one_notification_per_run(note_repos):
    note_repos["customer_repository"].get_customer.return_value = {"customer_id": "CUST-1"}
    note_repos["history_repository"].get_customer_history.return_value = [
        {"event_id": "EVT-0", "details": {"run_id": "RUN-1", "message": "old"}}]
    result = note.send_notification("CUST-1", "new text", run_id="RUN-1")
    assert result.success and result.data["sent"] is False
    note_repos["history_repository"].add_history_event.assert_not_called()


def test_notification_unknown_customer(note_repos):
    note_repos["customer_repository"].get_customer.return_value = None
    assert not note.send_notification("CUST-1", "hello").success


def test_notification_bad_message(note_repos):
    assert not note.send_notification("CUST-1", 123).success


# ----------------------------------------------------------------- registry
def test_registry_has_all_eight_tools():
    names = {s.name for s in registry.list_tools()}
    assert names == {
        "get_payment_log", "process_refund", "retry_order", "get_order",
        "create_replacement_order", "book_courier_pickup",
        "send_notification", "escalate_to_finance"}


def test_registry_read_only_flags():
    read_only = {s.name for s in registry.list_tools(read_only=True)}
    assert read_only == {"get_order", "get_payment_log"}


def test_registry_rejects_unknown_tool_and_arguments():
    assert not registry.call_tool("delete_everything").success
    assert not registry.call_tool("get_order", foo="x").success
    assert not registry.call_tool("get_order").success


def test_registry_describe_has_no_callable():
    assert all("func" not in d for d in registry.describe_tools())


# ------------------------------------------- one response format everywhere
@pytest.mark.parametrize("call", [
    lambda: order_api.get_order(""),
    lambda: order_api.create_replacement_order(""),
    lambda: order_api.book_courier_pickup(""),
    lambda: payment_api.get_payment_log(""),
    lambda: payment_api.process_refund("", 1),
    lambda: payment_api.retry_order(""),
    lambda: fin.escalate_to_finance("", "reason"),
    lambda: note.send_notification("", "hello"),
])
def test_every_tool_returns_toolresponse_on_bad_input(call):
    result = call()
    assert isinstance(result, ToolResponse)
    assert result.success is False and result.data is None and result.error

# ----------------------------------------------------- shared exceptions
def test_safe_tool_converts_team_exceptions_to_toolresponse():
    @safe_tool("demo")
    def raises(exc):
        raise exc

    for exc in (ToolError("a"), RuleViolation("b"), ApprovalRequired("c")):
        result = raises(exc)
        assert isinstance(result, ToolResponse)
        assert not result.success and result.error == str(exc)


def test_safe_tool_hides_unexpected_errors():
    @safe_tool("demo")
    def boom():
        raise RuntimeError("secret=abc123")

    result = boom()
    assert not result.success and "abc123" not in result.error


# ------------------------------------------------------------------ logging
def _format(message):
    record = logging.LogRecord("t", logging.INFO, __file__, 1, message, (), None)
    return json.loads(lc.JsonFormatter().format(record))


def test_json_log_has_request_and_run_id():
    lc.set_log_context(request_id="REQ-1", run_id="RUN-1")
    try:
        data = _format("hello")
    finally:
        lc.clear_log_context()
    assert data["request_id"] == "REQ-1" and data["run_id"] == "RUN-1"
    assert data["message"] == "hello" and data["level"] == "INFO"


def test_json_log_redacts_secrets():
    text = _format("api_key=abc123 password: hunter2 Authorization: Bearer xyz.789")["message"]
    for secret in ("abc123", "hunter2", "xyz.789"):
        assert secret not in text    