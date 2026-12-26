"""Check whether work that takes some days can finish by a deadline."""

from datetime import date, timedelta


def check_deadline(start_date: str, duration_days: int, deadline: str) -> dict:
    """Dates use YYYY-MM-DD. Days are calendar days, including weekends."""
    if type(duration_days) is not int or duration_days < 0:
        return _fail("duration_days must be a whole number, 0 or more.")
    try:
        start = date.fromisoformat(start_date)
        due = date.fromisoformat(deadline)
        finish = start + timedelta(days=duration_days)
    except (TypeError, ValueError, OverflowError):
        return _fail("Invalid date or duration.")

    spare = (due - finish).days
    return {
        "success": True,
        "data": {
            "finish_date": finish.isoformat(),
            "meets_deadline": spare >= 0,
            "days_spare": spare,
        },
        "error": None,
    }


def _fail(error: str) -> dict:
    return {"success": False, "data": None, "error": error}
