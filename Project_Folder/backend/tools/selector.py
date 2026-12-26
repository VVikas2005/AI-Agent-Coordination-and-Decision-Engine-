"""Rule-based selection: pick tools from what the scenario mentions."""

import logging
import re

from backend.tools.registry import ToolCallResult, call_tool

logger = logging.getLogger(__name__)

_ORDER_ID = re.compile(r"\bORD-[0-9]{4}\b", re.IGNORECASE)
_MAX_CALLS = 3


def select_and_run(scenario: str) -> list[ToolCallResult]:
    """Look up each different order ID mentioned, up to a safe limit."""
    if not isinstance(scenario, str):
        return []
    found = [match.upper() for match in _ORDER_ID.findall(scenario)]
    order_ids = list(dict.fromkeys(found))[:_MAX_CALLS]
    logger.info("Tool selection: get_order_status calls=%d", len(order_ids))
    return [
        call_tool("response", "get_order_status", order_id=order_id)
        for order_id in order_ids
    ]
