import pytest

from backend.tools.deadline import check_deadline


@pytest.mark.parametrize(
    "days, meets, spare", [(3, True, 2), (5, True, 0), (6, False, -1)]
)
def test_compares_finish_date_with_deadline(days, meets, spare):
    result = check_deadline("2026-12-26", days, "2026-12-31")
    assert result["success"]
    assert result["data"]["meets_deadline"] is meets
    assert result["data"]["days_spare"] == spare


@pytest.mark.parametrize(
    "start, days, deadline",
    [
        ("soon", 1, "2026-12-31"),
        ("2026-12-26", -1, "2026-12-31"),
        ("2026-12-26", 1.5, "2026-12-31"),
        ("2026-12-26", 1, None),
        ("2026-12-26", 10**10, "2026-12-31"),
    ],
)
def test_rejects_bad_input(start, days, deadline):
    result = check_deadline(start, days, deadline)
    assert not result["success"]
    assert result["data"] is None
    assert result["error"]
