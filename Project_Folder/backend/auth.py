from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from backend.database import get_database, normalize_username
from backend.security import hash_password, token_digest, verify_password

# Re-exported so callers/tests can import auth helpers from one module.
__all__ = [
    "bearer_scheme",
    "get_session_credentials",
    "get_current_user",
    "require_admin",
    "hash_password",
    "verify_password",
    "normalize_username",
    "public_user",
]


def public_user(user: dict[str, Any]) -> dict[str, str]:
    """Return only non-sensitive account fields for API responses."""
    return {
        "id": str(user.get("id") or user.get("_id") or ""),
        "username": str(user.get("username") or ""),
        "role": str(user.get("role") or "user"),
    }


bearer_scheme = HTTPBearer(auto_error=False)


def get_session_credentials(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials


def get_current_user(
    token: str = Depends(get_session_credentials),
    database: Database = Depends(get_database),
) -> dict[str, str]:
    session = database["sessions"].find_one(
        {
            "token_hash": token_digest(token),
            "expires_at": {"$gt": datetime.now(timezone.utc)},
        }
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    raw_user_id = str(session.get("user_id") or "")
    if not ObjectId.is_valid(raw_user_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your account is unavailable. Sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = database["users"].find_one(
        {"_id": ObjectId(raw_user_id), "is_active": True}
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your account is unavailable. Sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {
        "id": str(user["_id"]),
        "username": user["username"],
        "role": user["role"],
    }


def require_admin(
    user: dict[str, str] = Depends(get_current_user),
) -> dict[str, str]:
    if user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )
    return user
