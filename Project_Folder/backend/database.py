import logging
import os
import threading
from datetime import datetime, timezone

from fastapi import HTTPException, Request, status
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from backend.security import hash_password
from db.mongo import (
    StorageError,
    check_connection,
    get_database as get_mongo_database,
    is_production,
)
from db.repository import scenario_runs

logger = logging.getLogger(__name__)
_init_lock = threading.Lock()


def normalize_username(username: str) -> str:
    return username.strip().casefold()


def initialize_database(database: Database) -> None:
    users = database["users"]
    sessions = database["sessions"]
    reviews = database["scenario_reviews"]

    users.create_index("username_normalized", unique=True)
    users.create_index(
        "google_sub",
        unique=True,
        partialFilterExpression={"google_sub": {"$type": "string"}},
        name="unique_google_sub",
    )
    users.create_index(
        "email_normalized",
        unique=True,
        partialFilterExpression={"email_normalized": {"$type": "string"}},
        name="unique_email_normalized",
    )
    sessions.create_index("token_hash", unique=True)
    sessions.create_index("expires_at", expireAfterSeconds=0)
    reviews.create_index([("status", ASCENDING), ("created_at", ASCENDING)])
    reviews.create_index(
        [("user_id", ASCENDING), ("created_at", DESCENDING), ("_id", DESCENDING)]
    )
    reviews.create_index(
        "scenario_id",
        unique=True,
        partialFilterExpression={"scenario_id": {"$type": "string", "$gt": ""}},
        name="unique_scenario_id",
    )
    # A repeated client request_id must never create a second review/run.
    # Partial index keeps legacy reviews without request_id valid.
    reviews.create_index(
        [("user_id", ASCENDING), ("request_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"request_id": {"$type": "string"}},
        name="unique_user_request_id",
    )
    # The optional shared-answer cache uses update_one(..., upsert=True);
    # without a unique index concurrent writes can create duplicate keys.
    database["scenario_answer_cache"].create_index("cache_key", unique=True)

    admin_username = os.getenv("ADMIN_USERNAME", "Admin").strip()
    admin_password = os.getenv("ADMIN_PASSWORD", "Admin@123")
    if not admin_username or not admin_password.strip():
        raise RuntimeError("ADMIN_USERNAME and ADMIN_PASSWORD must not be blank.")
    if is_production() and admin_password == "Admin@123":
        logger.warning(
            "ADMIN_PASSWORD is using the default local development password in production. "
            "Set a strong ADMIN_PASSWORD environment variable."
        )

    normalized_username = normalize_username(admin_username)
    existing_admin = users.find_one(
        {"username_normalized": normalized_username},
        {"_id": 1},
    )
    if existing_admin is None:
        legacy_admin = None
        if normalized_username == "admin":
            legacy_admin = users.find_one(
                {"username_normalized": "a admin", "role": "admin"},
                {"_id": 1},
            )
        if legacy_admin is not None:
            users.update_one(
                {"_id": legacy_admin["_id"]},
                {
                    "$set": {
                        "username": admin_username,
                        "username_normalized": normalized_username,
                    }
                },
            )
        else:
            users.insert_one(
                {
                    "username": admin_username,
                    "username_normalized": normalized_username,
                    "password_hash": hash_password(admin_password),
                    "role": "admin",
                    "is_active": True,
                    "created_at": datetime.now(timezone.utc),
                }
            )


def ensure_app_database(app_state) -> Database:
    """Connect and initialize core + long-term memory collections using the shared client."""
    with _init_lock:
        existing = getattr(app_state, "database", None)
        if existing is not None and getattr(app_state, "memory_ready", False):
            return existing

        ok, error_message = check_connection()
        if not ok:
            app_state.database = None
            app_state.memory_ready = False
            app_state.mongo_error = error_message
            raise StorageError(error_message or "MongoDB is unavailable.")

        database = get_mongo_database()
        initialize_database(database)
        scenario_runs.ensure_indexes()

        app_state.database = database
        app_state.memory_ready = True
        app_state.mongo_error = None
        return database


def get_database(request: Request) -> Database:
    database = getattr(request.app.state, "database", None)
    if database is not None:
        return database
    try:
        return ensure_app_database(request.app.state)
    except (StorageError, PyMongoError) as error:
        logger.error("MongoDB unavailable during request: %s", error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database is unavailable: {error}",
        ) from error

