"""Load ALL seed data (Rahul Verma, ORD-5092, ORD-4871, policies, variants) with ONE command.

Owner: Memory & Database Developer + Tool Developer

Run from the repo root:   python scripts/seed_data.py

* Creates the MongoDB collections and unique indexes (needed for duplicate protection)
* Loads the baseline Rahul Verma scenario (db.mongo.seed_sample_data)
* Loads scenario VARIANTS that exercise each business rule
* Resets demo state (replacement orders and notifications made by earlier demo runs)
* Creates demo workflow runs in PostgreSQL if it is available

Safe to run again: sample documents are replaced, nothing else is touched.
All data is mock data marked with is_sample = true.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

# Make `db` importable when running `python scripts/seed_data.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db import mongo  # noqa: E402
from db.models import (  # noqa: E402
    DatabaseError,
    DuplicateRecordError,
    build_customer,
    build_history_event,
    build_order,
    build_payment,
    to_iso,
    utc_now,
)

SAMPLE = {"is_sample": True}

_KEYS = {
    mongo.CUSTOMERS: "customer_id",
    mongo.ORDERS: "order_id",
    mongo.PAYMENTS: "payment_id",
    mongo.CUSTOMER_HISTORY: "event_id",
}

BASELINE_ORDER_IDS = ["ORD-5092", "ORD-4871", "ORD-3310"]
BASELINE_CUSTOMER_IDS = ["CUST-1001"]

DEMO_RUNS = [("RUN-DEMO-001", "CUST-1001"), ("RUN-DEMO-002", "CUST-1003")]


def _ago(now: datetime, days: float) -> str:
    return to_iso(now - timedelta(days=days))


def _order(order_id, customer_id, status, now, created_days, amount=None,
           payment_id=None, delivered_days=None, items=None) -> Dict[str, Any]:
    return build_order({
        "order_id": order_id, "customer_id": customer_id, "status": status,
        "amount": amount, "currency": "INR", "payment_id": payment_id,
        "items": items or [],
        "delivered_at": _ago(now, delivered_days) if delivered_days is not None else None,
        "created_at": _ago(now, created_days), **SAMPLE})


def _payment(payment_id, order_id, customer_id, amount, now, status="Deducted") -> Dict[str, Any]:
    return build_payment({
        "payment_id": payment_id, "order_id": order_id, "customer_id": customer_id,
        "amount": amount, "currency": "INR", "status": status,
        "created_at": _ago(now, 1), **SAMPLE})


def build_variants(now: datetime) -> Dict[str, List[Dict[str, Any]]]:
    """Scenario variants, one business rule each."""
    earbuds = [{"name": "Wireless Earbuds", "quantity": 1}]

    customers = [
        build_customer({"customer_id": "CUST-1002", "name": "Priya Nair",
                        "email": "priya.nair@example.com", "abuse_flag": True, **SAMPLE}),
        build_customer({"customer_id": "CUST-1003", "name": "Arjun Rao",
                        "email": "arjun.rao@example.com", **SAMPLE}),
        build_customer({"customer_id": "CUST-1004", "name": "Meera Iyer",
                        "email": "meera.iyer@example.com", **SAMPLE}),
    ]

    orders = [
        _order("ORD-6001", "CUST-1003", "Failed", now, 1, 2500, "PAY-6001"),
        _order("ORD-6002", "CUST-1003", "Failed", now, 1, 2000, "PAY-6002"),
        _order("ORD-6003", "CUST-1003", "Failed", now, 1, 1200, "PAY-6003"),
        _order("ORD-6004", "CUST-1003", "Delivered", now, 15, delivered_days=10, items=earbuds),
        _order("ORD-6005", "CUST-1002", "Failed", now, 1, 800, "PAY-6005"),
        _order("ORD-6006", "CUST-1004", "Delivered", now, 6, delivered_days=3, items=earbuds),
    ]

    payments = [
        _payment("PAY-6001", "ORD-6001", "CUST-1003", 2500, now),
        _payment("PAY-6002", "ORD-6002", "CUST-1003", 2000, now),
        _payment("PAY-6003", "ORD-6003", "CUST-1003", 1200, now),
        _payment("PAY-6003B", "ORD-6003", "CUST-1003", 1200, now),  # duplicate charge
        _payment("PAY-6005", "ORD-6005", "CUST-1002", 800, now),
    ]

    history = [
        build_history_event({
            "event_id": f"EVT-SEED-V6-{n}", "customer_id": "CUST-1004",
            "event_type": "return", "order_id": f"ORD-RET-{n}",
            "details": {"status": "completed"},
            "created_at": _ago(now, days), **SAMPLE})
        for n, days in enumerate((30, 70, 120), start=1)  # 3 returns in 6 months
    ]

    return {mongo.CUSTOMERS: customers, mongo.ORDERS: orders,
            mongo.PAYMENTS: payments, mongo.CUSTOMER_HISTORY: history}


def seed_documents(docs_by_collection: Dict[str, List[Dict[str, Any]]]) -> Dict[str, int]:
    written: Dict[str, int] = {}
    for collection, docs in docs_by_collection.items():
        key = _KEYS[collection]
        for doc in docs:
            mongo.upsert_document(collection, {key: doc[key]}, doc)
        written[collection] = len(docs)
    return written


def reset_demo_state(order_ids: List[str], customer_ids: List[str]) -> Dict[str, int]:
    """Remove replacement orders and notifications created by earlier demo runs."""
    return {
        "replacement_orders_removed": mongo.delete_documents(
            mongo.ORDERS, {"replacement_for": {"$in": order_ids}}),
        "notifications_removed": mongo.delete_documents(
            mongo.CUSTOMER_HISTORY,
            {"event_type": "notification", "customer_id": {"$in": customer_ids}}),
    }


def seed_workflow_runs() -> None:
    """Create demo workflow runs in PostgreSQL (skipped if it is unavailable)."""
    print("== PostgreSQL ==")
    try:
        try:
            from db.repository import Workflowruns as workflow_repository
        except ImportError:
            from db.repository import workflowruns as workflow_repository
    except ImportError:
        print("Skipped: workflow repository or the Postgres driver is not available.")
        return

    for run_id, customer_id in DEMO_RUNS:
        try:
            workflow_repository.create_workflow_run(
                customer_id=customer_id, run_id=run_id, context=dict(SAMPLE))
            print(f"{run_id}: created")
        except DuplicateRecordError:
            print(f"{run_id}: already exists")
        except DatabaseError as exc:
            print(f"Skipped: PostgreSQL unavailable ({type(exc).__name__}).")
            return


def print_expected_behaviour() -> None:
    print("\n== Scenario variants and what the tools should do ==")
    rows = [
        ("ORD-5092 / ORD-4871", "Rahul Verma baseline (1499 INR deducted; earbuds delivered 4 days ago)"),
        ("ORD-6001", "2500 INR deducted -> refund needs Finance approval"),
        ("ORD-6002", "exactly 2000 INR deducted -> refund allowed without Finance"),
        ("ORD-6003", "two debits for one order -> duplicate charge, Finance approval"),
        ("ORD-6004", "delivered 10 days ago -> replacement / pickup blocked (window)"),
        ("ORD-6005", "customer CUST-1002 is flagged -> refund needs Finance approval"),
        ("ORD-6006", "CUST-1004 has 3 returns in 6 months -> high-risk customer"),
    ]
    for order_id, note in rows:
        print(f"{order_id:<22}{note}")
    print("\nRe-run this script before a demo: dates are relative to the time it runs.")


def main() -> int:
    print("== MongoDB ==")
    now = utc_now()
    variants = build_variants(now)
    order_ids = BASELINE_ORDER_IDS + [o["order_id"] for o in variants[mongo.ORDERS]]
    customer_ids = BASELINE_CUSTOMER_IDS + [c["customer_id"] for c in variants[mongo.CUSTOMERS]]

    try:
        print("collections:", mongo.init_collections())
        print("baseline   :", mongo.seed_sample_data())
        print("variants   :", seed_documents(variants))
        print("reset      :", reset_demo_state(order_ids, customer_ids))
    except DatabaseError as exc:
        print(f"MongoDB seeding failed ({type(exc).__name__}). "
              "Is MongoDB running and MONGO_URI set in your .env?")
        return 1

    seed_workflow_runs()
    print_expected_behaviour()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())