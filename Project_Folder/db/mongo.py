"""MongoDB connection helpers.

Configuration is read from the environment (a local ``.env`` is loaded when
``python-dotenv`` is installed):

* ``MONGO_URI``       - default ``mongodb://127.0.0.1:27017``
* ``MONGO_DB_NAME``   - default ``agent_engine``
* ``MONGO_TIMEOUT_MS`` - server selection timeout, default 3000

``MONGODB_URI`` / ``MONGODB_DB_NAME`` are accepted as aliases so existing
``.env.example`` files keep working.
"""
from __future__ import annotations

import os
import threading
from typing import Optional

from pymongo import MongoClient
from pymongo.errors import PyMongoError

try:  # optional: load a local .env file when python-dotenv is installed
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

DEFAULT_URI = "mongodb://127.0.0.1:27017"
DEFAULT_DB_NAME = "ai_decision_engine"

_client: Optional[MongoClient] = None
_lock = threading.Lock()


class StorageError(RuntimeError):
    """Raised when MongoDB is unavailable or a storage operation fails."""


def get_uri() -> str:
    """MongoDB connection string in use."""
    return (
        os.getenv("MONGO_URI")
        or os.getenv("MONGODB_URI")
        or DEFAULT_URI
    )


def get_db_name() -> str:
    """Name of the MongoDB database in use."""
    return (
        os.getenv("MONGO_DB_NAME")
        or os.getenv("MONGODB_DB_NAME")
        or os.getenv("MONGODB_DATABASE")
        or DEFAULT_DB_NAME
    )


def get_client() -> MongoClient:
    """Return the shared ``MongoClient`` (created lazily, thread-safe)."""
    global _client
    with _lock:
        if _client is None:
            try:
                timeout_ms = int(os.getenv("MONGO_TIMEOUT_MS", "3000"))
            except ValueError:
                timeout_ms = 3000
            try:
                _client = MongoClient(
                    get_uri(),
                    serverSelectionTimeoutMS=timeout_ms,
                )
            except (PyMongoError, ValueError) as error:
                raise StorageError(
                    f"Invalid MongoDB configuration: {error}"
                ) from error
        return _client


def get_database():
    """Return the configured ``pymongo.database.Database``."""
    try:
        return get_client()[get_db_name()]
    except StorageError:
        raise
    except PyMongoError as error:
        raise StorageError(f"MongoDB connection failed: {error}") from error


def get_collection(name: str):
    """Return a collection handle from the configured database."""
    return get_database()[name]


def ping() -> bool:
    """Return ``True`` when the MongoDB server answers."""
    try:
        get_client().admin.command("ping")
        return True
    except (PyMongoError, StorageError):
        return False


def close_client() -> None:
    """Close the shared client (used on application shutdown)."""
    global _client
    with _lock:
        if _client is not None:
            _client.close()
            _client = None
