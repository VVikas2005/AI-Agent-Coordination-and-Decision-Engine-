"""Mock Order Management tools.

Owner: Tool Developer

These tools use the database repository for storage and retrieval.
They simulate replacement creation and courier pickup booking.
No real courier or external order-management service is contacted.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict

from app.schemas.common import ToolResponse
from app.common.exceptions import RuleViolation, ToolError
from app.tools.tool_wrapper import require_id, safe_tool
from db.models import DuplicateRecordError, days_since, utc_now_iso
from db.repository import orders as order_repository

logger = logging.getLogger(__name__)

# ======================= SAFE DEFAULTS (assumptions) =======================
STATUS_REPLACEMENT_CREATED = "replacement_created"
STATUS_PICKUP_BOOKED = "pickup_booked"

# Original-order statuses (lower case) that allow each action.
# pickup_booked is allowed for replacements so both actions work in either order.
REPLACEMENT_ELIGIBLE_STATUSES = {"delivered", STATUS_PICKUP_BOOKED}
PICKUP_ELIGIBLE_STATUSES = {"delivered"}


def _return_window_days() -> int:
    """Defects must be reported within this many days of delivery.

    Read from RETURN_WINDOW_DAYS in .env; falls back to 7.
    """
    try:
        return int(os.getenv("RETURN_WINDOW_DAYS", "7"))
    except ValueError:
        return 7
# ===========================================================================


def _status_of(order: Dict[str, Any]) -> str:
    return str(order.get("status") or "").strip().lower()


def _require_within_return_window(order: Dict[str, Any]) -> None:
    """Raise ToolError if the order is outside the return window."""
    delivered_at = order.get("delivered_at")
    if not delivered_at:
        raise ToolError(
            "Delivery date is unknown, so the return window cannot be checked."
        )

    try:
        days = days_since(delivered_at)
    except (ValueError, TypeError):
        raise ToolError("Order has an invalid delivery date.")

    limit = _return_window_days()
    if days is not None and days > limit:
        raise RuleViolation(
            f"Delivered more than {limit} days ago, so the return window has passed."
        )


def _replacement_result(
    replacement: Dict[str, Any], created: bool, message: str
) -> ToolResponse:
    return ToolResponse.ok({
        "replacement": replacement,
        "message": message,
        "created": created,
        "simulated": True,
    })


@safe_tool("get_order")
def get_order(order_id: str) -> ToolResponse:
    """Retrieve an order using its ID."""
    order_id = require_id(order_id, "order_id")

    order = order_repository.get_order(order_id)
    if order is None:
        raise ToolError("Order not found.")

    return ToolResponse.ok(order)


@safe_tool("create_replacement_order")
def create_replacement_order(order_id: str) -> ToolResponse:
    """Create a simulated replacement order.

    The replacement ID is always REP-<order_id>, so the unique index on
    order_id prevents a second replacement for the same original order.
    No real shipment is started.
    """
    order_id = require_id(order_id, "order_id")
    replacement_id = f"REP-{order_id}"

    original = order_repository.get_order(order_id)
    if original is None:
        raise ToolError("Original order not found.")

    # Already created? Return it (safe to call repeatedly).
    existing = order_repository.get_order(replacement_id)
    if existing is not None:
        return _replacement_result(existing, False, "Replacement already exists.")

    customer_id = original.get("customer_id")
    if not customer_id:
        raise ToolError("Original order has no valid customer information.")

    if _status_of(original) not in REPLACEMENT_ELIGIBLE_STATUSES:
        raise ToolError("Order status does not allow a replacement.")

    _require_within_return_window(original)

    replacement_data = {
        "order_id": replacement_id,
        "customer_id": customer_id,
        "status": STATUS_REPLACEMENT_CREATED,
        "amount": original.get("amount"),
        "currency": original.get("currency", "INR"),
        "items": original.get("items", []),
        "payment_id": None,
        "delivered_at": None,
        "replacement_for": order_id,
        "status_history": [{
            "status": STATUS_REPLACEMENT_CREATED,
            "at": utc_now_iso(),
            "note": f"Replacement for {order_id}",
        }],
    }

    try:
        replacement = order_repository.store_order(replacement_data)
    except DuplicateRecordError:
        # Another call created it between our check and the insert.
        existing = order_repository.get_order(replacement_id)
        return _replacement_result(
            existing or {"order_id": replacement_id},
            False,
            "Replacement already exists.",
        )

    logger.info(
        "Replacement created. original_order_id=%s replacement_order_id=%s",
        order_id,
        replacement_id,
    )

    return _replacement_result(
        replacement, True, "Replacement order created successfully."
    )


@safe_tool("book_courier_pickup")
def book_courier_pickup(order_id: str) -> ToolResponse:
    """Simulate booking a courier pickup for an order.

    This only updates the order status in the database.
    No real courier is contacted or booked.
    """
    order_id = require_id(order_id, "order_id")

    order = order_repository.get_order(order_id)
    if order is None:
        raise ToolError("Order not found.")

    pickup_reference = f"PICKUP-{order_id}"
    history = order.get("status_history") or []

    # Same pickup must not be booked twice.
    if any(entry.get("note") == pickup_reference for entry in history):
        return ToolResponse.ok({
            "order_id": order_id,
            "pickup_reference": pickup_reference,
            "message": "Pickup was already booked (simulated).",
            "booked": False,
            "simulated": True,
        })

    if _status_of(order) not in PICKUP_ELIGIBLE_STATUSES:
        raise ToolError("Order status does not allow a pickup booking.")

    _require_within_return_window(order)

    updated_order = order_repository.update_order_status(
        order_id,
        status=STATUS_PICKUP_BOOKED,
        note=pickup_reference,
    )

    logger.info(
        "Pickup booked. order_id=%s pickup_reference=%s",
        order_id,
        pickup_reference,
    )

    return ToolResponse.ok({
        "order_id": order_id,
        "pickup_reference": pickup_reference,
        "status": updated_order.get("status", STATUS_PICKUP_BOOKED),
        "message": "Courier pickup simulated. No real courier was booked.",
        "booked": True,
        "simulated": True,
    })