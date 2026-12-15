<<<<<<< HEAD
import os
from datetime import datetime, timezone

from fastapi import HTTPException, Request, status
from pymongo import ASCENDING
from pymongo.database import Database

from backend.security import hash_password


def normalize_username(username: str) -> str:
    return username.strip().casefold()


def initialize_database(database: Database) -> None:
    users = database["users"]
    sessions = database["sessions"]
    reviews = database["scenario_reviews"]

    users.create_index("username_normalized", unique=True)
    sessions.create_index("token_hash", unique=True)
    sessions.create_index("expires_at", expireAfterSeconds=0)
    reviews.create_index([("status", ASCENDING), ("created_at", ASCENDING)])

    admin_username = os.getenv("ADMIN_USERNAME", "Admin").strip()
    admin_password = os.getenv("ADMIN_PASSWORD", "Admin@123")
    if not admin_username or not admin_password:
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


def get_database(request: Request) -> Database:
    database = getattr(request.app.state, "database", None)
    if database is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        )
    return database
=======
"""Backend-specific MongoDB collections and startup initialization."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from fastapi import Request
from pymongo import ASCENDING
from pymongo.database import Database


def initialize_database(database: Database[dict[str, Any]]) -> None:
    """Create auth/review indexes and add the configured admin if absent."""
    users = database["users"]
    users.create_index([("username", ASCENDING)], unique=True)
    from backend.auth import hash_password, normalize_username

    for user in users.find({}, {"username": 1, "username_normalized": 1}):
        stored_username = user.get("username")
        if not isinstance(stored_username, str):
            raise ValueError("A stored username must be a string.")
        normalized = normalize_username(stored_username)
        if not normalized:
            raise ValueError("A stored username cannot be empty.")
        if user.get("username_normalized") != normalized:
            users.update_one(
                {"_id": user["_id"]},
                {"$set": {"username_normalized": normalized}},
            )
    users.create_index([("username_normalized", ASCENDING)], unique=True)

    sessions = database["sessions"]
    sessions.create_index([("token_hash", ASCENDING)], unique=True)
    sessions.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)

    database["scenario_reviews"].create_index(
        [("user_id", ASCENDING), ("created_at", ASCENDING)]
    )
    database["scenario_reviews"].create_index(
        [("user_id", ASCENDING), ("scenario_key", ASCENDING), ("created_at", ASCENDING)]
    )
    database["scenario_reviews"].create_index(
        [("status", ASCENDING), ("created_at", ASCENDING)]
    )
    database["scenario_answer_cache"].create_index(
        [("cache_key", ASCENDING)], unique=True
    )

    username = os.getenv("ADMIN_USERNAME", "Admin").strip()
    username_normalized = normalize_username(username)
    password = os.getenv("ADMIN_PASSWORD", "Admin@123")
    if not username or not password:
        raise ValueError("ADMIN_USERNAME and ADMIN_PASSWORD must not be empty.")

    if users.find_one({"username_normalized": username_normalized}, {"_id": 1}) is None:
        users.insert_one(
            {
                "username": username,
                "username_normalized": username_normalized,
                "password_hash": hash_password(password),
                "role": "admin",
                "created_at": datetime.now(timezone.utc),
            }
        )


def get_database(request: Request) -> Database[dict[str, Any]]:
    """Return the MongoDB database attached to the running FastAPI app."""
    return request.app.state.database
>>>>>>> Memory-&-Database-Developer
