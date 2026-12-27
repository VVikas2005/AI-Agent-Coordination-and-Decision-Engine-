"""Review lifecycle over HTTP against a real MongoDB.

Only the language model is scripted. Skipped when MongoDB is not reachable.
Each test uses its own database, which is dropped afterwards.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api.routes import scenarios as scenario_routes
from backend.main import app
from backend.tests.test_scenario_analysis import FakeChatClient
from db import mongo

SCENARIO = "A supplier may miss next month's deliveries."
ADMIN = ("ReviewAdmin", "Review-admin-pass-1")


@pytest.fixture
def api(monkeypatch):
    name = f"review_test_{uuid4().hex[:10]}"
    for variable in ("MONGO_DB_NAME", "MONGODB_DATABASE", "MONGODB_DB_NAME"):
        monkeypatch.setenv(variable, name)
    monkeypatch.setenv("ADMIN_USERNAME", ADMIN[0])
    monkeypatch.setenv("ADMIN_PASSWORD", ADMIN[1])
    mongo.close_client()
    if not mongo.ping():
        pytest.skip("MongoDB is not running")
    monkeypatch.setattr(scenario_routes, "ollama_client", FakeChatClient())
    with TestClient(app) as client:
        yield Api(client, mongo.get_database())
        mongo.get_client().drop_database(name)


class Api:
    def __init__(self, client, database):
        self.client, self.db = client, database
        self.admin = self._login(*ADMIN, "admin")
        self.owner = self._signup("owner")
        self.other = self._signup("intruder")

    def _login(self, username, password, role):
        response = self.client.post("/api/auth/login", json={
            "username": username, "password": password, "role": role})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def _signup(self, username):
        response = self.client.post("/api/auth/signup", json={
            "username": username, "password": "User-pass-12345"})
        assert response.status_code in (200, 201), response.text
        return self._login(username, "User-pass-12345", "user")

    def submit(self):
        response = self.client.post("/api/scenarios/analyze", headers=self.owner,
                                    json={"scenario": SCENARIO, "request_id": uuid4().hex})
        assert response.status_code == 200, response.text
        return response.json()

    def act(self, review_id, action, expect=200, headers=None, path="actions", **body):
        response = self.client.post(f"/api/admin/reviews/{review_id}/{path}",
                                    headers=headers or self.admin,
                                    json={"action": action, **body})
        assert response.status_code == expect, response.text
        return response.json()

    def get(self, path, headers=None, expect=200):
        response = self.client.get(path, headers=headers or self.owner)
        assert response.status_code == expect, response.text
        return response.json()


def assert_withheld(api, item, status):
    """No route may hand the owner AI text for a decision that is not published."""
    result = api.get(f"/api/scenarios/{item['id']}")
    assert (result["status"], result["recommendation"]) == (status, None)
    assert result["agents"] == [] and result["report"] == {} and result["evidence"]["items"] == []
    run = api.get(f"/api/runs/{item['run_id']}")
    assert run["status"] == status and run["agents"] == [] and run["report"] == {}
    assert "Confirm supplier ETA" not in run["recommendation"]
    assert api.get("/api/runs?q=Confirm+supplier+ETA") == []
    assert api.get(f"/api/scenarios/{item['id']}/review")["versions"] == []
    progress = api.get(f"/api/scenarios/progress/{item['run_id']}")
    assert "outputs" not in progress


def test_submission_is_pending_versioned_and_withheld(api):
    item = api.submit()
    assert_withheld(api, item, "pending_review")
    history = api.get(f"/api/admin/reviews/{item['id']}/history", api.admin)
    assert [v["action"] for v in history["versions"]] == ["submitted"]
    assert history["versions"][0]["recommendation"] and history["versions"][0]["evidence"]["items"]
    assert [a["action"] for a in history["audit_log"]] == ["submitted"]


def test_only_administrators_review_and_users_see_only_their_own(api):
    item = api.submit()
    base = f"/api/admin/reviews/{item['id']}"
    for path in ("/api/admin/reviews", "/api/admin/reviews/counts", f"{base}/history", "/api/admin/quality"):
        assert api.client.get(path).status_code == 401
        api.get(path, api.owner, expect=403)
    for path in ("actions", "publish"):
        api.act(item["id"], "approve_ai", expect=403, headers=api.owner, path=path)
    comment = api.client.post(f"{base}/comments", headers=api.owner, json={"body": "hi"})
    assert comment.status_code == 403
    for path in (f"/api/scenarios/{item['id']}", f"/api/scenarios/{item['id']}/review",
                 f"/api/runs/{item['run_id']}"):
        api.get(path, api.other, expect=404)
    stolen = api.client.post(f"/api/scenarios/{item['id']}/clarification",
                             headers=api.other, json={"response": "x"})
    assert stolen.status_code == 404
    assert api.get("/api/runs", api.other) == []
    assert_withheld(api, item, "pending_review")


def test_clarification_round_trip_keeps_internal_comments_private(api):
    item = api.submit()
    base = f"/api/admin/reviews/{item['id']}"
    for body in ({"body": "internal only"}, {"body": "for the owner", "shared": True}):
        assert api.client.post(f"{base}/comments", headers=api.admin, json=body).status_code == 200
    api.act(item["id"], "request_clarification", expect=422)
    api.act(item["id"], "request_clarification", reason="What is the current stock?")
    assert_withheld(api, item, "needs_clarification")
    seen = api.get(f"/api/scenarios/{item['id']}/review")
    assert [c["body"] for c in seen["comments"]] == ["for the owner", "What is the current stock?"]
    assert "internal only" not in str(seen)

    answer = api.client.post(f"/api/scenarios/{item['id']}/clarification",
                             headers=api.owner, json={"response": "Ten days of stock."})
    assert answer.status_code == 200 and answer.json()["status"] == "pending_review"
    again = api.client.post(f"/api/scenarios/{item['id']}/clarification",
                            headers=api.owner, json={"response": "again"})
    assert again.status_code == 409
    history = api.get(f"{base}/history", api.admin)
    assert [v["action"] for v in history["versions"]] == [
        "submitted", "request_clarification", "clarification_response"]
    added = history["versions"][-1]["evidence"]["items"][-1]
    assert (added["claim"], added["status"]) == ("Ten days of stock.", "USER_PROVIDED")
    assert "Ten days of stock." not in str(history["versions"][0]["evidence"])
    events = [e["type"] for e in api.get(f"/api/scenarios/progress/{item['run_id']}")["events"]]
    assert events[-2:] == ["review_clarification_requested", "clarification_received"]


def test_approval_is_held_until_published(api):
    item = api.submit()
    api.act(item["id"], "publish", expect=409)
    api.act(item["id"], "approve", recommendation="Held wording.")
    assert_withheld(api, item, "approved")
    assert api.get("/api/runs?q=Held+wording") == []
    feedback = api.client.post(f"/api/runs/{item['run_id']}/feedback", headers=api.owner,
                               json={"helpful": True})
    assert feedback.status_code == 409
    second = api.submit()
    assert second["memory_used"] == []  # held decisions are not memory
    assert api.get("/api/admin/reviews/counts", api.admin)["approved"] == 1
    listed = api.get("/api/admin/reviews?status=approved", api.admin)
    assert [r["id"] for r in listed] == [item["id"]]

    api.act(item["id"], "publish")
    result = api.get(f"/api/scenarios/{item['id']}")
    assert (result["status"], result["recommendation"]) == ("published", "Held wording.")
    assert result["agents"] and result["review_action"] == "edit_approve"
    run = api.get(f"/api/runs/{item['run_id']}")
    assert (run["status"], run["recommendation"]) == ("published", "Held wording.")
    seen = api.get(f"/api/scenarios/{item['id']}/review")
    assert [v["recommendation"] for v in seen["versions"]] == ["Held wording."]
    third = api.submit()
    assert item["run_id"] in third["memory_used"]
    events = [e["type"] for e in api.get(f"/api/scenarios/progress/{item['run_id']}")["events"]]
    assert events[-2:] == ["review_approved", "review_published"]


def test_reject_reopen_and_audit_trail(api):
    item = api.submit()
    api.act(item["id"], "reject", expect=422, reason="   ")
    api.act(item["id"], "reject", reason="Costs are missing.")
    assert_withheld(api, item, "rejected")
    assert api.get(f"/api/runs/{item['run_id']}")["review_note"] == "Costs are missing."
    assert api.get(f"/api/scenarios/{item['id']}/review")["comments"][0]["kind"] == "rejection_reason"
    api.act(item["id"], "approve_ai", expect=409)
    api.act(item["id"], "reopen", reason="New quote arrived.")
    api.act(item["id"], "approve_ai", reason="Checked the quote.")

    audit = api.get(f"/api/admin/reviews/{item['id']}/history", api.admin)["audit_log"]
    assert [(a["action"], a["from_status"], a["to_status"], a["reason"]) for a in audit[1:]] == [
        ("reject", "pending_review", "rejected", "Costs are missing."),
        ("reopen", "rejected", "pending_review", "New quote arrived."),
        ("approve_ai", "pending_review", "published", "Checked the quote."),
    ]
    assert all(a["actor_username"] == ADMIN[0] and a["actor_id"] and a["timestamp"] for a in audit[1:])
    owner_view = api.get(f"/api/scenarios/{item['id']}/review")
    assert "New quote arrived." not in str(owner_view) and "Checked the quote." not in str(owner_view)
    by_reviewer = api.get(f"/api/admin/reviews?status=all&reviewer={ADMIN[0]}", api.admin)
    assert [r["id"] for r in by_reviewer] == [item["id"]]


def test_manual_override_can_be_withdrawn_and_ai_output_restored(api):
    item = api.submit()
    api.act(item["id"], "manual", path="publish", recommendation="Call the supplier today.")
    run = api.get(f"/api/runs/{item['run_id']}")
    assert run["recommendation"] == "Call the supplier today." and run["agents"] == []
    version = api.get(f"/api/scenarios/{item['id']}/review")["versions"][0]
    assert version["source"] == "manual" and version["evidence"]["items"] == []

    api.act(item["id"], "reopen", reason="Revise.")
    assert_withheld(api, item, "pending_review")
    api.act(item["id"], "approve_ai")
    run = api.get(f"/api/runs/{item['run_id']}")
    assert run["agents"] and run["report"] and "Confirm supplier ETA" in run["recommendation"]
    assert run["agent_count"] == len(run["agents"])


def test_stale_locked_and_concurrent_actions_are_refused(api):
    item = api.submit()
    api.act(item["id"], "approve", expected_version=1)
    api.act(item["id"], "publish", expect=409, expected_version=1)

    other = api.submit()
    reviews = api.db["scenario_reviews"]
    from db.repository import scenario_runs
    from bson import ObjectId
    with scenario_runs.review_lock(reviews, ObjectId(other["id"])):
        api.act(other["id"], "approve_ai", expect=409)

    def attempt(action):
        return api.client.post(f"/api/admin/reviews/{other['id']}/actions", headers=api.admin,
                               json={"action": action, "reason": "race"}).status_code

    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(attempt, ["approve_ai", "reject"]))
    assert codes == [200, 409]
    stored = reviews.find_one({"_id": ObjectId(other["id"])})
    assert len(stored["audit_log"]) == 2 and "lock_token" not in stored
    run = api.db["scenario_runs"].find_one({"run_id": other["run_id"]})
    assert run["review_status"] == stored["status"]


def test_records_saved_before_stage_11_still_work(api):
    owner_id = str(api.db["users"].find_one({"username": "owner"})["_id"])
    now = datetime.now(timezone.utc)
    review_id = api.db["scenario_reviews"].insert_one({
        "user_id": owner_id, "username": "owner", "scenario": SCENARIO, "model": "test-model",
        "draft_recommendation": "Old draft.", "final_recommendation": "Old final.", "agents": [],
        "status": "approved", "review_action": "edit_approve", "reviewed_by_username": "Admin",
        "reviewed_at": now, "approval_reason": "Flagged.", "created_at": now,
    }).inserted_id
    result = api.get(f"/api/scenarios/{review_id}")
    assert (result["status"], result["recommendation"]) == ("published", "Old final.")
    history = api.get(f"/api/admin/reviews/{review_id}/history", api.admin)
    assert [(v["recommendation"], v["reconstructed"]) for v in history["versions"]] == [
        ("Old draft.", True), ("Old final.", True)]
    assert api.get("/api/admin/reviews/counts", api.admin)["published"] == 1
    api.act(str(review_id), "reopen", reason="Recheck.")
    assert api.get(f"/api/scenarios/{review_id}")["recommendation"] is None
    assert len(api.get(f"/api/admin/reviews/{review_id}/history", api.admin)["versions"]) == 3
