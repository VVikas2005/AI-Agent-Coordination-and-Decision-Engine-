"""SIMULATED order system. Sample data only; no real service is contacted."""

import re

_ORDERS = {
    "ORD-1001": "shipped",
    "ORD-1002": "delayed",
    "ORD-1003": "delivered",
}


def get_order_status(order_id: str) -> dict:
    if not isinstance(order_id, str):
        return _fail("order_id must look like ORD-1001.")
    order_id = order_id.strip().upper()
    if not re.fullmatch(r"ORD-[0-9]{4}", order_id):
        return _fail("order_id must look like ORD-1001.")
    if order_id not in _ORDERS:
        return _fail("Order not found in the simulated data.")
    return {
        "success": True,
        "data": {"order_id": order_id, "status": _ORDERS[order_id], "simulated": True},
        "error": None,
    }


def _fail(error: str) -> dict:
    return {"success": False, "data": None, "error": error}
