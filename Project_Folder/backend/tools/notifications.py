"""SIMULATED notifications. Nothing is sent to anyone."""

_RECIPIENTS = frozenset({"customer", "manager", "admin"})
_MAX_LENGTH = 500


def send_notification(recipient: str, message: str) -> dict:
    if not isinstance(recipient, str) or recipient not in _RECIPIENTS:
        return _fail("recipient must be customer, manager or admin.")
    if (
        not isinstance(message, str)
        or not message.strip()
        or len(message) > _MAX_LENGTH
    ):
        return _fail("message must be 1 to 500 characters.")
    return {
        "success": True,
        "data": {"recipient": recipient, "status": "simulated", "simulated": True},
        "error": None,
    }


def _fail(error: str) -> dict:
    return {"success": False, "data": None, "error": error}
