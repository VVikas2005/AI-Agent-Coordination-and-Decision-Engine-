"""Customer notification tool (simulated).

Owner: Tool Developer

No real email, SMS or message is sent. The notification is recorded in
the customer's history so the workflow can show what was "sent".
"""

from __future__ import annotations

import logging
from typing import Optional

from app.schemas.common import ToolResponse
from app.common.exceptions import ToolError
from app.tools.tool_wrapper import require_id, require_text, safe_tool
from db.repository import customer_history as history_repository

try:  # the repo __init__ spells this module "coustomers"
    from db.repository import customers as customer_repository
except ImportError:
    from db.repository import coustomers as customer_repository

logger = logging.getLogger(__name__)

EVENT_TYPE = "notification"


@safe_tool("send_notification")
def send_notification(
    customer_id: str, message: str, run_id: Optional[str] = None
) -> ToolResponse:
    """Simulate one notification to a customer.

    With run_id: only ONE notification per run (the combined final
    confirmation). Without run_id: an identical message is not repeated.
    """
    customer_id = require_id(customer_id, "customer_id")
    message = require_text(message, "message", max_len=1000)
    if run_id is not None:
        run_id = require_id(run_id, "run_id")

    if customer_repository.get_customer(customer_id) is None:
        raise ToolError("Customer not found.")

    previous = history_repository.get_customer_history(
        customer_id, event_type=EVENT_TYPE, limit=100
    )
    for event in previous:
        details = event.get("details")
        if not isinstance(details, dict):
            continue
        same = (
            details.get("run_id") == run_id
            if run_id
            else details.get("message") == message
        )
        if same:
            return ToolResponse.ok({
                "customer_id": customer_id,
                "notification_id": event.get("event_id"),
                "sent": False,
                "simulated": True,
                "message": "A notification was already recorded.",
            })

    event = history_repository.add_history_event(
        customer_id,
        EVENT_TYPE,
        details={"channel": "simulated", "message": message, "run_id": run_id},
    )

    logger.info("Notification recorded (simulated). customer_id=%s", customer_id)

    return ToolResponse.ok({
        "customer_id": customer_id,
        "notification_id": event.get("event_id"),
        "sent": True,
        "simulated": True,
        "message": "Notification simulated. No real message was sent.",
    })