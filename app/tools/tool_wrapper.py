"""Shared helpers for all tools: input validation, safe errors, logging.

Owner: Tool Developer (coordinate with the Security & Validation Developer).
"""

from __future__ import annotations

import functools
import logging
import math
import re
from typing import Any, Callable

from app.common.exceptions import ApprovalRequired, RuleViolation, ToolError
from app.schemas.common import ToolResponse

logger = logging.getLogger(__name__)

# Letters, digits, - and _ only; max 64 characters (e.g. ORD-5092).
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def require_id(value: Any, field: str) -> str:
    """Validate an ID such as order_id, run_id or customer_id."""
    if not isinstance(value, str):
        raise ToolError(f"{field} must be a string.")
    value = value.strip()
    if not value:
        raise ToolError(f"{field} is required.")
    if not ID_PATTERN.match(value):
        raise ToolError(f"{field} has an invalid format.")
    return value


def require_amount(value: Any) -> float:
    """Validate a money amount: a positive, finite number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ToolError("amount must be a number.")
    if not math.isfinite(value) or value <= 0:
        raise ToolError("amount must be a positive number.")
    return round(float(value), 2)


def require_text(value: Any, field: str, max_len: int = 500) -> str:
    """Validate free text (reason, message)."""
    if not isinstance(value, str):
        raise ToolError(f"{field} must be a string.")
    text = value.strip()
    if not text:
        raise ToolError(f"{field} is required.")
    if len(text) > max_len:
        raise ToolError(f"{field} cannot exceed {max_len} characters.")
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in text):
        raise ToolError(f"{field} contains invalid characters.")
    return text


def _failure(tool_name: str, category: str, message: str) -> ToolResponse:
    logger.info(
        "tool=%s status=failed category=%s",
        tool_name,
        category,
        extra={
            "tool": tool_name,
            "status": "failed",
            "failure_category": category,
            "error": message,
        },
    )
    return ToolResponse.fail(message)


def safe_tool(tool_name: str) -> Callable:
    """Decorator: every tool returns a ToolResponse and never leaks errors.

    * ToolError / RuleViolation / ApprovalRequired -> their safe message is returned
    * any other Exception -> generic message; only the error TYPE is logged
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> ToolResponse:
            try:
                result = func(*args, **kwargs)
            except ToolError as exc:
                return _failure(tool_name, "tool_error", str(exc))
            except RuleViolation as exc:
                return _failure(tool_name, "rule_violation", str(exc))
            except ApprovalRequired as exc:
                return _failure(tool_name, "approval_required", str(exc))
            except Exception as exc:  # noqa: BLE001 - last line of defence
                logger.error(
                    "tool=%s status=failed category=internal_error error_type=%s",
                    tool_name,
                    type(exc).__name__,
                    extra={
                        "tool": tool_name,
                        "status": "failed",
                        "failure_category": "internal_error",
                        "error_type": type(exc).__name__,
                    },
                )
                return ToolResponse.fail(f"{tool_name} failed due to an internal error.")

            if not isinstance(result, ToolResponse):
                logger.error("tool=%s returned a non-ToolResponse value", tool_name)
                return ToolResponse.fail(f"{tool_name} returned an invalid result.")

            status = "success" if result.success else "failed"
            logger.info(
                "tool=%s status=%s",
                tool_name,
                status,
                extra={"tool": tool_name, "status": status},
            )
            return result

        return wrapper

    return decorator