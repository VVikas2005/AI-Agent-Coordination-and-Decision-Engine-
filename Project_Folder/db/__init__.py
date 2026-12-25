"""MongoDB access layer for the decision engine."""

from db.mongo import (
    StorageError,
    close_client,
    get_client,
    get_collection,
    get_database,
    ping,
)

__all__ = [
    "StorageError",
    "close_client",
    "get_client",
    "get_collection",
    "get_database",
    "ping",
]
