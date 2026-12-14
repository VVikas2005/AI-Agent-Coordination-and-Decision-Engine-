import pytest

from database import mongo, postgre
from memory.longterm import retrieve_policy
from memory.shared_memory import SharedMemory, SharedMemoryConflict
from memory.shortterm import ShortTermMemory


def test_short_term_memory_caps_messages_and_copies_context() -> None:
    memory = ShortTermMemory(max_messages=2)
    memory.add_message("customer-1", "run-1", "customer", "first", persist=False)
    memory.add_message("customer-1", "run-1", "agent", "second", persist=False)
    memory.add_message("customer-1", "run-1", "customer", "third", persist=False)

    messages = memory.get_recent_messages("customer-1", "run-1")
    assert [message["content"] for message in messages] == ["second", "third"]

    context = memory.set_workflow_context(
        "customer-1", "run-1", {"facts": ["verified"]}
    )
    context["facts"].append("mutated")
    assert memory.get_workflow_context("customer-1", "run-1") == {
        "facts": ["verified"]
    }
    with pytest.raises(ValueError):
        ShortTermMemory(max_messages=0)


def test_shared_memory_enforces_writer_and_version() -> None:
    memory = SharedMemory()
    entry = memory.write("run-1", "plan", {"steps": ["check"]}, "planning")
    entry["value"]["steps"].append("mutated")

    assert memory.read("run-1", "plan") == {"steps": ["check"]}
    with pytest.raises(SharedMemoryConflict):
        memory.write("run-1", "plan", {"steps": []}, "research")

    updated = memory.write(
        "run-1",
        "plan",
        {"steps": ["check", "decide"]},
        "planning",
        expected_version=1,
    )
    assert updated["version"] == 2
    assert memory.read_all("run-1")["plan"]["steps"] == ["check", "decide"]
    missing_default = {"mutable": []}
    assert memory.read("run-1", "missing", missing_default) == missing_default
    missing_default["mutable"].append("changed")
    assert memory.read("run-1", "missing", {"mutable": []}) == {"mutable": []}


def test_long_term_memory_retrieves_relevant_policy(monkeypatch) -> None:
    monkeypatch.setattr(
        "memory.longterm.list_policies",
        lambda **kwargs: [
            {
                "policy_id": "POL-1",
                "title": "Payment refund",
                "keywords": ["refund", "deducted"],
                "content": "Review deducted payments for failed orders.",
                "active": True,
            },
            {
                "policy_id": "POL-2",
                "title": "Delivery",
                "keywords": ["delivery"],
                "content": "Delivery guidance.",
                "active": True,
            },
        ],
    )

    policies = retrieve_policy("refund for deducted payment")

    assert [policy["policy_id"] for policy in policies] == ["POL-1"]
    assert policies[0]["retrieval_method"] == "keyword"


def test_database_environment_uses_existing_project_names(monkeypatch) -> None:
    monkeypatch.delenv("POSTGRES_ENABLED", raising=False)
    assert not postgre.is_enabled()
    monkeypatch.setenv("MONGODB_URI", "mongodb://mongo.example:27017")
    monkeypatch.setenv("MONGODB_DATABASE", "decision_test")
    monkeypatch.delenv("MONGO_URI", raising=False)
    monkeypatch.delenv("MONGO_DB_NAME", raising=False)
    monkeypatch.setenv("POSTGRES_ENABLED", "true")

    assert mongo.get_db_name() == "decision_test"
    assert postgre.is_enabled()
