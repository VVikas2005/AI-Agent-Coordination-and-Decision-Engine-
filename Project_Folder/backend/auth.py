<<<<<<< HEAD
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import Depends, HTTPException, status
=======
"""Bearer-token authentication backed by MongoDB."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request
>>>>>>> Memory-&-Database-Developer
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from backend.database import get_database
<<<<<<< HEAD
from backend.security import token_digest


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

    user = database["users"].find_one(
        {"_id": ObjectId(session["user_id"]), "is_active": True}
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your account is unavailable. Sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

=======

_HASH_ALGORITHM = "sha256"
_HASH_ITERATIONS = 310_000
_SESSION_DAYS = 7
_bearer = HTTPBearer(auto_error=False)


def normalize_username(username: str) -> str:
    """Return a trimmed, case-insensitive lookup key for a username."""
    return username.strip().casefold()


def hash_password(password: str) -> str:
    """Return a versioned PBKDF2 hash with a unique random salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        _HASH_ALGORITHM, password.encode("utf-8"), salt, _HASH_ITERATIONS
    )
    return f"pbkdf2_sha256${_HASH_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    """Check a password against the stored versioned PBKDF2 hash."""
    try:
        scheme, iterations_text, salt_hex, digest_hex = password_hash.split("$")
        iterations = int(iterations_text)
        if scheme != "pbkdf2_sha256" or not 100_000 <= iterations <= 1_000_000:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (AttributeError, TypeError, ValueError):
        return False

    actual = hashlib.pbkdf2_hmac(
        _HASH_ALGORITHM, password.encode("utf-8"), salt, iterations
    )
    return hmac.compare_digest(actual, expected)


def public_user(user: dict[str, Any]) -> dict[str, str]:
    """Expose only the identity and role needed by the frontend."""
>>>>>>> Memory-&-Database-Developer
    return {
        "id": str(user["_id"]),
        "username": user["username"],
        "role": user["role"],
    }


<<<<<<< HEAD
def require_admin(
    user: dict[str, str] = Depends(get_current_user),
) -> dict[str, str]:
    if user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )
    return user
=======
def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Authentication required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict[str, str]:
    """Resolve an unexpired bearer token to its user."""
    if credentials is None or credentials.scheme.casefold() != "bearer":
        raise _unauthorized()

    database: Database[dict[str, Any]] = request.app.state.database
    token_hash = hashlib.sha256(credentials.credentials.encode("utf-8")).hexdigest()
    session = database["sessions"].find_one(
        {
            "token_hash": token_hash,
            "expires_at": {"$gt": datetime.now(timezone.utc)},
        }
    )
    if session is None:
        raise _unauthorized()

    user = database["users"].find_one({"_id": session["user_id"]})
    if user is None:
        raise _unauthorized()
    return public_user(user)


def require_admin(
    user: dict[str, str] = Depends(get_current_user),
) -> dict[str, str]:
    """Require an authenticated administrator."""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return user


def create_session(
    database: Database[dict[str, Any]], user_id: Any
) -> str:
    """Persist a hashed token and return the raw bearer token once."""
    token = secrets.token_urlsafe(32)
    database["sessions"].insert_one(
        {
            "token_hash": hashlib.sha256(token.encode("utf-8")).hexdigest(),
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc),
            "expires_at": datetime.now(timezone.utc) + timedelta(days=_SESSION_DAYS),
        }
    )
    return token
>>>>>>> Memory-&-Database-Developer
