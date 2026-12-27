import logging
import os
import threading
from datetime import datetime, timezone

from fastapi import HTTPException, Request, status
from pymongo import ASCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from backend.security import hash_password
from db.mongo import StorageError, get_db_name
from db.repository import scenario_runs, tool_executions

logger = logging.getLogger(__name__)
_connect_lock = threading.Lock()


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
    reviews.create_index([("user_id", ASCENDING), ("run_id", ASCENDING)])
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


def connect_database(state) -> Database | None:
    """Initialise the database once MongoDB answers; ``None`` until it does.

    Called at startup and again by later requests, so an API that started
    before MongoDB recovers without a restart.
    """
    client = getattr(state, "mongo_client", None)
    if client is None:
        return None
    with _connect_lock:
        if getattr(state, "database", None) is not None:
            return state.database
        try:
            client.admin.command("ping")
            database = client[get_db_name()]
            initialize_database(database)
        except PyMongoError as error:
            logger.warning("MongoDB unavailable: %s", error)
            return None
        try:
            scenario_runs.ensure_indexes()
            tool_executions.ensure_indexes()
            logger.info("Long-term memory ready (database=%s)", get_db_name())
        except StorageError as error:
            logger.warning("Long-term memory storage unavailable: %s", error)
        state.database = database
        return database


def get_database(request: Request) -> Database:
    database = getattr(request.app.state, "database", None)
    if database is None:
        database = connect_database(request.app.state)
    if database is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        )
    return database
