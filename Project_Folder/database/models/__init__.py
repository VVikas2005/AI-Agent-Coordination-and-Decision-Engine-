from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any


def to_iso(value: Any) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


class DatabaseError(Exception):
    pass


class DatabaseConnectionError(DatabaseError):
    pass


class DuplicateRecordError(DatabaseError):
    pass


class RecordNotFoundError(DatabaseError):
    pass


class ValidationError(DatabaseError):
    pass
