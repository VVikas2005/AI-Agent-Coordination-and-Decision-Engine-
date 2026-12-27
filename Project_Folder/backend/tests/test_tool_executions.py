import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from db.repository import tool_executions as tx


class Collection:
    def __init__(self):
        self.docs = {}

    def insert_one(self, doc):
        self.docs[doc["_id"]] = dict(doc)

    def update_one(self, query, change):
        self.docs[query["_id"]].update(change["$set"])


@pytest.fixture
def store(monkeypatch):
    collection = Collection()
    monkeypatch.setattr(tx, "get_collection", lambda _name: collection)
    token = tx._group.set(None)
    yield collection
    tx._group.reset(token)


def test_nothing_is_recorded_outside_a_request(store):
    assert tx.tracked("add")(lambda a: a + 1)(1) == 2
    assert store.docs == {}


def test_model_retry_failure_and_redaction(store):
    tx.begin("u1")
    with tx.call("language_model", "model", "password: hunter2") as record:
        record["output"] = "bad"
    with pytest.raises(TimeoutError):
        with tx.call("language_model", "model", "again"):
            raise TimeoutError("slow")
    first, second = store.docs.values()
    assert (first["status"], second["status"], second["attempt"]) == ("retried", "failed", 2)
    assert "hunter2" not in first["input"] and "slow" in second["error"]
    assert second["duration_ms"] >= 0


def test_storage_failure_never_breaks_the_call(monkeypatch):
    monkeypatch.setattr(tx, "get_collection", lambda _name: 1 / 0)
    tx.begin("u1")
    assert tx.tracked("add")(lambda a: a + 1)(1) == 2


@pytest.mark.parametrize("secret", [
    "asha.k@example.co.in", "+91 98765 43210", "9876543210", "(080) 2345 6789",
    "4111 1111 1111 1111", "1234 5678 9012", "ABCDE1234F", "123-45-6789", "10.20.30.40",
    "sk-abcdefghij1234567890", "hunter2",
])
def test_personal_data_and_secrets_are_masked(secret):
    text = f"password: {secret}" if secret == "hunter2" else secret
    for stored in (tx._safe(f"Contact {text} today"), tx._safe({"note": f"line one\n{text}"})):
        assert secret not in stored


def test_json_password_is_masked():
    assert "hunter2" not in tx._safe({"password": "hunter2"})


@pytest.mark.parametrize("harmless", [
    "2026-12-26T10:15:00+00:00", "Budget is 500000 rupees", "RUN-8A048F8AE407",
    "version 2.5 took 1234.5678 ms", "Team of 10 people",
])
def test_ordinary_text_is_kept(harmless):
    assert tx.redact(harmless) == harmless


def test_retention_setting(monkeypatch):
    for value, days in (("7", 7), ("0", 0), ("-1", 30), ("soon", 30)):
        monkeypatch.setenv("TOOL_HISTORY_RETENTION_DAYS", value)
        assert tx.retention_days() == days


@pytest.fixture
def database(monkeypatch):
    """A throwaway database on a real MongoDB server; skipped when none is running."""
    client = MongoClient(os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017"),
                         serverSelectionTimeoutMS=500)
    try:
        client.admin.command("ping")
    except PyMongoError:
        pytest.skip("MongoDB is not running")
    db = client[f"tool_test_{uuid4().hex[:8]}"]
    monkeypatch.setattr(tx, "get_collection", lambda name: db[name])
    token = tx._group.set(None)
    yield db
    tx._group.reset(token)
    client.drop_database(db.name)


def _record(user, count, gated=True, run_id=None):
    tx.begin(user, user, gated=gated)
    for number in range(count):
        with tx.call("score_options", "workflow", {"n": number}) as record:
            record["output"] = "done"
    if run_id:
        tx.link_run(run_id)


def test_pagination_filtering_and_ownership(database):
    _record("alice", 7)
    _record("bob", 2)
    first = tx.query("alice", page=1, page_size=5)
    last = tx.query("alice", page=99, page_size=5)
    assert (first["total"], len(first["items"]), last["page"], len(last["items"])) == (7, 5, 2, 2)
    assert not {"input", "output", "error"} & set(first["items"][0])
    assert tx.query("alice", status="failed")["total"] == 0
    assert tx.query(None)["total"] == 9 and tx.query(None, username="bob")["total"] == 2
    assert tx.get_one(first["items"][0]["id"], "bob", database.reviews) is None


def test_review_gate(database):
    _record("alice", 1, run_id="RUN-1")
    record_id = tx.query("alice")["items"][0]["id"]
    database.reviews.insert_one({"run_id": "RUN-1", "user_id": "alice", "status": "pending_review"})
    assert tx.get_one(record_id, "alice", database.reviews)["input"] is None
    assert tx.get_one(record_id, None, database.reviews)["input"]
    database.reviews.update_one({}, {"$set": {"status": "approved"}})
    assert tx.get_one(record_id, "alice", database.reviews)["output"] == "done"


def test_unlinked_content_is_private_to_an_ungated_owner(database):
    _record("alice", 1, gated=False)
    record_id = tx.query("alice")["items"][0]["id"]
    assert tx.get_one(record_id, "alice", database.reviews)["input"]
    assert tx.get_one(record_id, None, database.reviews)["input"] is None


def test_retention_index_and_expiry(database, monkeypatch):
    collection = database[tx.COLLECTION]
    _record("alice", 2)
    collection.update_one({}, {"$set": {"started_at": datetime.now(timezone.utc) - timedelta(days=10)}})
    for value, seconds in (("30", 30 * 86400), ("7", 7 * 86400), ("0", None)):
        monkeypatch.setenv("TOOL_HISTORY_RETENTION_DAYS", value)
        tx.ensure_indexes()
        index = collection.index_information().get(tx.TTL_INDEX, {})
        assert index.get("expireAfterSeconds") == seconds
    monkeypatch.setenv("TOOL_HISTORY_RETENTION_DAYS", "7")
    assert tx.query("alice")["total"] == 1
