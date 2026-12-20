"""Tool registry: lets agents discover and call the 8 tools safely.

Owner: Tool Developer

Each tool has a name, description, parameters, a read_only flag and the
callable. Agents should call tools through call_tool(), which checks the
tool name and arguments first and always returns a ToolResponse.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from app.schemas.common import ToolResponse
from app.tools import finance_escalation, notification, order_api, payment_api

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: Dict[str, Dict[str, Any]]
    read_only: bool
    func: Callable[..., ToolResponse]


def _param(type_: str, description: str, required: bool = True) -> Dict[str, Any]:
    return {"type": type_, "description": description, "required": required}


_ORDER_ID = _param("string", "Order ID, e.g. ORD-5092")
_RUN_ID = _param("string", "Workflow run ID")

_SPECS: List[ToolSpec] = [
    ToolSpec(
        "get_payment_log",
        "Read the payment records of an order.",
        {"order_id": _ORDER_ID},
        True,
        payment_api.get_payment_log,
    ),
    ToolSpec(
        "process_refund",
        "Simulate a refund. Never exceeds the debited amount, runs once per "
        "payment, and needs Finance approval when required.",
        {
            "order_id": _ORDER_ID,
            "amount": _param("number", "Refund amount in INR"),
            "run_id": _param("string", "Workflow run ID (needed if Finance approval applies)", False),
        },
        False,
        payment_api.process_refund,
    ),
    ToolSpec(
        "retry_order",
        "Simulate retrying a failed order. Safe to call more than once.",
        {"order_id": _ORDER_ID},
        False,
        payment_api.retry_order,
    ),
    ToolSpec(
        "get_order",
        "Read an order.",
        {"order_id": _ORDER_ID},
        True,
        order_api.get_order,
    ),
    ToolSpec(
        "create_replacement_order",
        "Simulate creating a replacement order. One replacement per order.",
        {"order_id": _ORDER_ID},
        False,
        order_api.create_replacement_order,
    ),
    ToolSpec(
        "book_courier_pickup",
        "Simulate booking a courier pickup. No real courier is contacted.",
        {"order_id": _ORDER_ID},
        False,
        order_api.book_courier_pickup,
    ),
    ToolSpec(
        "send_notification",
        "Simulate a customer notification. One combined message per run.",
        {
            "customer_id": _param("string", "Customer ID, e.g. CUST-1001"),
            "message": _param("string", "Message text (max 1000 characters)"),
            "run_id": _param("string", "Workflow run ID", False),
        },
        False,
        notification.send_notification,
    ),
    ToolSpec(
        "escalate_to_finance",
        "Create a pending Finance approval request. Never approves anything.",
        {
            "run_id": _RUN_ID,
            "reason": _param("string", "Why Finance must review (max 500 characters)"),
            "order_id": _param("string", "Order this approval is for", False),
        },
        False,
        finance_escalation.escalate_to_finance,
    ),
]

_REGISTRY: Dict[str, ToolSpec] = {spec.name: spec for spec in _SPECS}


def get_tool(name: str) -> Optional[ToolSpec]:
    """Return the tool spec, or None if the name is unknown."""
    return _REGISTRY.get(name) if isinstance(name, str) else None


def list_tools(read_only: Optional[bool] = None) -> List[ToolSpec]:
    """List tools. read_only=True gives only the read-only tools."""
    return [s for s in _SPECS if read_only is None or s.read_only == read_only]


def describe_tools(read_only: Optional[bool] = None) -> List[Dict[str, Any]]:
    """Tool metadata without the callable (safe to put in an agent prompt)."""
    return [
        {
            "name": s.name,
            "description": s.description,
            "parameters": s.parameters,
            "read_only": s.read_only,
        }
        for s in list_tools(read_only)
    ]


def call_tool(name: str, **kwargs: Any) -> ToolResponse:
    """Validate the tool name and arguments, then run the tool."""
    spec = get_tool(name)
    if spec is None:
        return ToolResponse.fail("Unknown tool.")

    if set(kwargs) - set(spec.parameters):
        return ToolResponse.fail("Unexpected argument supplied.")

    missing = [n for n, p in spec.parameters.items() if p["required"] and n not in kwargs]
    if missing:
        return ToolResponse.fail(f"Missing argument(s): {', '.join(missing)}.")

    try:
        return spec.func(**kwargs)
    except Exception as exc:  # noqa: BLE001
        logger.error("tool=%s registry error_type=%s", spec.name, type(exc).__name__)
        return ToolResponse.fail("Tool execution failed.")