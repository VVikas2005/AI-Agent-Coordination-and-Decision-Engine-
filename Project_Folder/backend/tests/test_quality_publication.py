"""The user quality view must not count a held approval as published."""
from backend.api.routes import scenarios


class _Reviews:
    """Returns one held approval, honouring the query projection."""

    document = {
        "user_id": "u1", "status": "approved", "awaiting_publication": True,
        "approval_reason": "Low confidence.", "review_action": "approve_ai",
    }

    def find(self, _filters, projection):
        return [{k: v for k, v in self.document.items() if projection.get(k)}]


def test_held_approval_is_awaiting_publication(monkeypatch):
    monkeypatch.setattr(scenarios.scenario_runs, "get_quality_stats", lambda user_id=None: {})

    reviews = scenarios.scenario_run_quality({"scenario_reviews": _Reviews()}, {"id": "u1"})["reviews"]

    assert reviews["awaiting_publication"] == 1
    assert reviews["published"] == 0
    assert reviews["ai_approval_rate"] is None
