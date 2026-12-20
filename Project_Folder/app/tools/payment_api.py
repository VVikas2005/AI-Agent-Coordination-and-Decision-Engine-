"""Mock Payment tools.

Owner: Tool Developer

Reads payment data through the repository and simulates refunds and
order retries. No real money moves. Business rules live in the
SAFE DEFAULTS block below so the Workflow team can change them in one place.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

from app.schemas.common import ToolResponse
from app.tools.finance_escalation import FINANCE_REQUEST_TYPE
from app.common.exceptions import ApprovalRequired, RuleViolation, ToolError
from app.tools.tool_wrapper import require_amount, require_id, safe_tool
from db.repository import approval as approval_repository
from db.repository import orders as order_repository
from db.repository import payments as payment_repository

try:
    from db.repository import customers as customer_repository
except ImportError:
    from db.repository import coustomers as customer_repository

logger = logging.getLogger(__name__)

# ======================= SAFE DEFAULTS (assumptions) =======================
# Status names are compared in lower case.
DEBITED_STATUSES = {"deducted", "debited", "paid", "success", "captured"}
REFUNDED_STATUSES = {"refunded"}
REFUNDED_STATUS = "Refunded"
RETRY_ELIGIBLE_ORDER_STATUSES = {"failed"}
RETRY_STATUS = "retry_initiated"


def _approval_limit() -> float:
    """Finance approval is needed ABOVE this amount (exactly 2000 is allowed).

    Read from PAYMENT_APPROVAL_LIMIT in .env; falls back to 2000.
    """
    try:
        return float(os.getenv("PAYMENT_APPROVAL_LIMIT", "2000"))
    except ValueError:
        return 2000.0
# ===========================================================================

_PUBLIC_FIELDS = (
    "payment_id", "order_id", "customer_id", "amount", "currency",
    "status", "method", "created_at", "updated_at", "status_history",
)


def _status(record: Dict[str, Any]) -> str:
    return str(record.get("status") or "").strip().lower()


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _approval_reasons(
    order: Dict[str, Any], debited: List[Dict[str, Any]], debited_amount: float
) -> List[str]:
    """Return the reasons (if any) why Finance approval is required."""
    reasons: List[str] = []

    if debited_amount > _approval_limit():
        reasons.append("amount is above the Finance approval limit")

    if len(debited) > 1:
        reasons.append("possible duplicate charge")

    customer_id = order.get("customer_id")
    if customer_id:
        customer = customer_repository.get_customer(customer_id)
        if customer and customer.get("abuse_flag"):
            reasons.append("customer is flagged for review")

    return reasons


def _has_finance_approval(order_id: str, run_id: Optional[str]) -> bool:
    """True only if Finance APPROVED an escalation for this run and order."""
    if not run_id:
        return False

    for approval in approval_repository.get_approvals_for_run(run_id, status="approved"):
        if approval.get("request_type") != FINANCE_REQUEST_TYPE:
            continue
        details = approval.get("details")
        if not isinstance(details, dict):
            continue  # fail closed
        scoped_order = details.get("order_id")
        if scoped_order in (None, order_id):
            return True
    return False


@safe_tool("get_payment_log")
def get_payment_log(order_id: str) -> ToolResponse:
    """Return the payment records for an order. Nothing is invented."""
    order_id = require_id(order_id, "order_id")

    payments = payment_repository.get_payments_for_order(order_id)
    if not payments:
        raise ToolError("No payment record found for this order.")

    return ToolResponse.ok({
        "order_id": order_id,
        "payments": [
            {field: p.get(field) for field in _PUBLIC_FIELDS} for p in payments
        ],
    })


@safe_tool("process_refund")
def process_refund(
    order_id: str, amount: float, run_id: Optional[str] = None
) -> ToolResponse:
    """Simulate a refund.

    run_id is needed only when Finance approval is required: the refund
    runs only if Finance approved an escalation for that run and order.
    A payment is refunded once; a repeated call returns "already processed".
    """
    order_id = require_id(order_id, "order_id")
    amount = require_amount(amount)
    if run_id is not None:
        run_id = require_id(run_id, "run_id")

    order = order_repository.get_order(order_id)
    if order is None:
        raise ToolError("Order not found.")

    payments = payment_repository.get_payments_for_order(order_id)
    if not payments:
        raise ToolError("No payment record found for this order.")

    # 1. Duplicate protection: already refunded -> do nothing.
    refunded = [p for p in payments if _status(p) in REFUNDED_STATUSES]
    if refunded:
        return ToolResponse.ok({
            "order_id": order_id,
            "payment_id": refunded[0].get("payment_id"),
            "refunded": False,
            "simulated": True,
            "message": "Refund was already processed for this payment.",
        })

    # 2. The refund must come from a payment that was actually debited.
    debited = [p for p in payments if _status(p) in DEBITED_STATUSES]
    if not debited:
        raise ToolError("No debited payment found, so nothing can be refunded.")

    payment = debited[0]
    debited_amount = payment.get("amount")
    if not _is_number(debited_amount):
        raise RuleViolation("Payment record has an invalid amount.")

    # 3. Never refund more than the amount debited.
    if amount > debited_amount:
        raise RuleViolation("Refund amount cannot exceed the amount debited.")

    # 4. Finance approval check BEFORE the write.
    reasons = _approval_reasons(order, debited, float(debited_amount))
    if reasons and not _has_finance_approval(order_id, run_id):
        raise ApprovalRequired(
            "Finance approval is required before this refund can run: "
            + "; ".join(reasons) + "."
        )

    # 5. Execute (simulated) by recording the new payment status.
    currency = payment.get("currency", "INR")
    payment_id = payment.get("payment_id")
    payment_repository.update_payment_status(
        payment_id,
        REFUNDED_STATUS,
        note=f"Simulated refund of {amount:.2f} {currency}",
    )

    logger.info("Refund simulated. order_id=%s payment_id=%s", order_id, payment_id)

    return ToolResponse.ok({
        "order_id": order_id,
        "payment_id": payment_id,
        "refund_id": f"REF-{payment_id}",
        "amount": amount,
        "currency": currency,
        "refunded": True,
        "simulated": True,
        "message": "Refund simulated. No real money was moved.",
    })


@safe_tool("retry_order")
def retry_order(order_id: str) -> ToolResponse:
    """Simulate retrying a failed order. Safe to call more than once."""
    order_id = require_id(order_id, "order_id")

    order = order_repository.get_order(order_id)
    if order is None:
        raise ToolError("Order not found.")

    retry_reference = f"RETRY-{order_id}"
    history = order.get("status_history") or []

    # Duplicate protection: a retry was already recorded.
    if any(entry.get("note") == retry_reference for entry in history):
        return ToolResponse.ok({
            "order_id": order_id,
            "retry_reference": retry_reference,
            "retried": False,
            "simulated": True,
            "message": "Retry was already recorded.",
        })

    if _status(order) not in RETRY_ELIGIBLE_ORDER_STATUSES:
        raise ToolError("Only failed orders can be retried.")

    # Retrying after money was already debited could charge the customer twice.
    payments = payment_repository.get_payments_for_order(order_id)
    if any(_status(p) in DEBITED_STATUSES for p in payments):
        raise ToolError(
            "Payment was already debited for this order. Use the refund process "
            "instead of a retry."
        )

    order_repository.update_order_status(order_id, RETRY_STATUS, note=retry_reference)

    logger.info("Retry simulated. order_id=%s", order_id)

    return ToolResponse.ok({
        "order_id": order_id,
        "retry_reference": retry_reference,
        "retried": True,
        "simulated": True,
        "message": "Order retry simulated. No real payment was attempted.",
    })