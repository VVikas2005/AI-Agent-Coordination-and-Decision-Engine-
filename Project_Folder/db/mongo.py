"""MongoDB connection helpers.

Configuration is read from the environment (``Project_Folder/.env`` is loaded
when ``python-dotenv`` is installed, without overriding existing environment
variables):

* ``MONGODB_URI`` (alias: ``MONGO_URI``) - required in production; defaults to
  ``mongodb://127.0.0.1:27017`` for local development only
* ``MONGODB_DATABASE`` (aliases: ``MONGO_DB_NAME``, ``MONGODB_DB_NAME``) -
  default ``ai_decision_engine``
* ``MONGO_TIMEOUT_MS`` - server selection timeout in ms (default ``5000``
  locally, ``10000`` in production)
* ``APP_ENV`` / ``ENVIRONMENT`` - set to ``production`` for cloud deploys
  (``RENDER=true`` is also detected automatically)
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from pymongo import MongoClient
from pymongo.errors import PyMongoError

try:  # optional: load Project_Folder/.env when python-dotenv is installed
    from dotenv import load_dotenv

    _ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
    if _ENV_PATH.exists():
        load_dotenv(_ENV_PATH)
    else:
        load_dotenv()
except ImportError:  # pragma: no cover
    pass

try:  # optional: use certifi CA bundle for MongoDB Atlas TLS handshakes
    import certifi
except ImportError:  # pragma: no cover
    certifi = None  # type: ignore[assignment]

DEFAULT_LOCAL_URI = "mongodb://127.0.0.1:27017"
# Kept for backward compatibility with any caller referencing DEFAULT_URI.
DEFAULT_URI = DEFAULT_LOCAL_URI
DEFAULT_DB_NAME = "ai_decision_engine"

_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

_client: Optional[MongoClient] = None
_client_uri: Optional[str] = None
_lock = threading.Lock()


class StorageError(RuntimeError):
    """Raised when MongoDB is unavailable or a storage operation fails."""


def is_production() -> bool:
    """Return True when running in a production/cloud deployment environment."""
    env = (os.getenv("APP_ENV") or os.getenv("ENVIRONMENT") or "").strip().lower()
    if env in {"production", "prod"}:
        return True
    if env in {"development", "dev", "local", "test"}:
        return False
    return os.getenv("RENDER", "").strip().lower() in {"1", "true", "yes"}


def is_localhost_url(url: str) -> bool:
    """Return True if a connection URL targets a loopback/localhost address."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").strip().lower()
        return host in _LOCAL_HOSTS
    except ValueError:
        return False


def _configured_uri() -> str:
    return (
        (os.getenv("MONGODB_URI") or "").strip()
        or (os.getenv("MONGO_URI") or "").strip()
    )


def get_uri() -> str:
    """Return the configured MongoDB connection string.

    In local development, falls back to ``mongodb://127.0.0.1:27017``.
    In production (``RENDER=true`` or ``APP_ENV=production``), refuses to
    silently fall back to localhost.
    """
    uri = _configured_uri()
    if uri:
        if is_production() and is_localhost_url(uri):
            raise StorageError(
                "MONGODB_URI points to localhost in production. "
                "Set MONGODB_URI to your MongoDB Atlas connection string."
            )
        return uri
    if is_production():
        raise StorageError(
            "MONGODB_URI (or MONGO_URI) is not set in production. "
            "Set MONGODB_URI to your MongoDB Atlas connection string."
        )
    return DEFAULT_LOCAL_URI


def get_db_name() -> str:
    """Name of the MongoDB database in use."""
    return (
        (os.getenv("MONGODB_DATABASE") or "").strip()
        or (os.getenv("MONGO_DB_NAME") or "").strip()
        or (os.getenv("MONGODB_DB_NAME") or "").strip()
        or DEFAULT_DB_NAME
    )


def get_timeout_ms() -> int:
    """Return the configured MongoDB server selection timeout in milliseconds."""
    default = 10000 if is_production() else 5000
    raw = (os.getenv("MONGO_TIMEOUT_MS") or "").strip()
    if not raw:
        return default
    try:
        return max(1000, int(raw))
    except ValueError:
        return default


def _build_client_kwargs(uri: str, timeout_ms: int) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"serverSelectionTimeoutMS": timeout_ms}
    lowered = uri.lower()
    uses_tls = (
        lowered.startswith("mongodb+srv://")
        or "tls=true" in lowered
        or "ssl=true" in lowered
    )
    if uses_tls and certifi is not None:
        kwargs["tlsCAFile"] = certifi.where()
    return kwargs


def _sanitize_error(error: BaseException, uri: Optional[str] = None) -> str:
    """Strip credentials/URI details from MongoDB error strings."""
    message = str(error)
    if uri and uri in message:
        message = message.replace(uri, "<MONGODB_URI>")
    return message


def get_client() -> MongoClient:
    """Return the shared ``MongoClient`` (created lazily, thread-safe)."""
    global _client, _client_uri
    with _lock:
        uri = get_uri()
        if _client is not None and _client_uri != uri:
            _client.close()
            _client = None
            _client_uri = None
        if _client is None:
            timeout_ms = get_timeout_ms()
            try:
                _client = MongoClient(uri, **_build_client_kwargs(uri, timeout_ms))
                _client_uri = uri
            except (PyMongoError, ValueError) as error:
                raise StorageError(
                    f"Invalid MongoDB configuration: {_sanitize_error(error, uri)}"
                ) from error
        return _client


def get_database():
    """Return the configured ``pymongo.database.Database``."""
    try:
        return get_client()[get_db_name()]
    except StorageError:
        raise
    except PyMongoError as error:
        raise StorageError(
            f"MongoDB connection failed: {_sanitize_error(error, _client_uri)}"
        ) from error


def get_collection(name: str):
    """Return a collection handle from the configured database."""
    return get_database()[name]


def check_connection() -> tuple[bool, Optional[str]]:
    """Ping MongoDB and return ``(connected, sanitized_error)``."""
    try:
        client = get_client()
        client.admin.command("ping", maxTimeMS=min(get_timeout_ms(), 3000))
        return True, None
    except (PyMongoError, StorageError) as error:
        return False, _sanitize_error(error, _configured_uri())


def ping() -> bool:
    """Return ``True`` when the MongoDB server answers."""
    ok, _ = check_connection()
    return ok


def close_client() -> None:
    """Close the shared client (used on application shutdown)."""
    global _client, _client_uri
    with _lock:
        if _client is not None:
            _client.close()
            _client = None
            _client_uri = None

