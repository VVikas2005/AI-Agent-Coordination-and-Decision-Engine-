"""Mock Order Management tools.

Owner: Tool Developer

These tools use the database repository for storage and retrieval.
They simulate replacement creation and courier pickup booking.
No real courier or external order-management service is contacted.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, Optional

from app.schemas.common import ToolResponse
from db.models import DuplicateRecordError, utc_now_iso
from db.repository import orders as order_repository

logger = logging.getLogger(__name__)

# --- ASSUMPTIONS: confirm with the Tech Lead ------------------------------
# Allowed characters for order IDs (confirm the official format).
ORDER_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

STATUS_REPLACEMENT_CREATED = "replacement_created"
STATUS_PICKUP_BOOKED = "pickup_booked"

# Original-order statuses (lower case) that allow each action.
# pickup_booked is allowed for replacements so the two actions work
# in either order.
REPLACEMENT_ELIGIBLE_STATUSES = {"delivered", STATUS_PICKUP_BOOKED}
PICKUP_ELIGIBLE_STATUSES = {"delivered"}
# --------------------------------------------------------------------------


def _validate_order_id(order_id: Any) -> Optional[str]:
    """Return an error message if order_id is invalid, else None."""
    if not isinstance(order_id, str):
        return "order_id must be a string."

    order_id = order_id.strip()

    if not order_id:
        return "order_id is required."

    if not ORDER_ID_PATTERN.match(order_id):
        return "order_id has an invalid format."

    return None


def _status_of(order: Dict[str, Any]) -> str:
    return str(order.get("status") or "").strip().lower()


def _replacement_result(
    replacement: Dict[str, Any], created: bool, message: str
) -> ToolResponse:
    return ToolResponse.ok({
        "replacement": replacement,
        "message": message,
        "created": created,
        "simulated": True,
    })


def get_order(order_id: str) -> ToolResponse:
    """Retrieve an order using its ID."""
    error = _validate_order_id(order_id)

    if error:
        return ToolResponse.fail(error)

    order_id = order_id.strip()

    try:
        order = order_repository.get_order(order_id)

        if order is None:
            return ToolResponse.fail("Order not found.")

        return ToolResponse.ok(order)

    except Exception as exc:
        logger.error(
            "get_order failed. order_id=%s error_type=%s",
            order_id,
            type(exc).__name__,
        )
        return ToolResponse.fail("Unable to retrieve the order.")


def create_replacement_order(order_id: str) -> ToolResponse:
    """Create a simulated replacement order.

    The replacement ID is always REP-<order_id>, so the unique index on
    order_id prevents a second replacement for the same original order.
    No real shipment is started.
    """
    error = _validate_order_id(order_id)

    if error:
        return ToolResponse.fail(error)

    order_id = order_id.strip()
    replacement_id = f"REP-{order_id}"

    try:
        original = order_repository.get_order(order_id)

        if original is None:
            return ToolResponse.fail("Original order not found.")

        # Already created? Return it (safe to call repeatedly).
        existing = order_repository.get_order(replacement_id)
        if existing is not None:
            return _replacement_result(
                existing, False, "Replacement already exists."
            )

        customer_id = original.get("customer_id")
        if not customer_id:
            return ToolResponse.fail(
                "Original order has no valid customer information."
            )

        if _status_of(original) not in REPLACEMENT_ELIGIBLE_STATUSES:
            return ToolResponse.fail(
                "Order status does not allow a replacement."
            )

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
            # Another call created it between our check and insert.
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

    except Exception as exc:
        logger.error(
            "create_replacement_order failed. order_id=%s error_type=%s",
            order_id,
            type(exc).__name__,
        )
        return ToolResponse.fail("Unable to create the replacement order.")


def book_courier_pickup(order_id: str) -> ToolResponse:
    """Simulate booking a courier pickup for an order.

    This only updates the order status in the database.
    No real courier is contacted or booked.
    """
    error = _validate_order_id(order_id)

    if error:
        return ToolResponse.fail(error)

    order_id = order_id.strip()

    try:
        order = order_repository.get_order(order_id)

        if order is None:
            return ToolResponse.fail("Order not found.")

        pickup_reference = f"PICKUP-{order_id}"
        history = order.get("status_history") or []

        # Same pickup must not be booked twice.
        already_booked = any(
            entry.get("note") == pickup_reference for entry in history
        )

        if already_booked:
            return ToolResponse.ok({
                "order_id": order_id,
                "pickup_reference": pickup_reference,
                "message": "Pickup was already booked (simulated).",
                "booked": False,
                "simulated": True,
            })

        if _status_of(order) not in PICKUP_ELIGIBLE_STATUSES:
            return ToolResponse.fail(
                "Order status does not allow a pickup booking."
            )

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

    except Exception as exc:
        logger.error(
            "book_courier_pickup failed. order_id=%s error_type=%s",
            order_id,
            type(exc).__name__,
        )
        return ToolResponse.fail("Unable to book courier pickup.")