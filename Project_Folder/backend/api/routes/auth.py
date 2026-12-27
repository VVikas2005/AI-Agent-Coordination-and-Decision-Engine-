import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from backend.api.schemas.auth import (
    GoogleLoginRequest,
    LoginRequest,
    LoginResponse,
    SignupRequest,
    UserResponse,
)
from backend.auth import get_current_user, get_session_credentials
from backend.database import get_database, normalize_username
from backend.security import hash_password, token_digest, verify_password


router = APIRouter(prefix="/api/auth", tags=["authentication"])
SESSION_LIFETIME = timedelta(hours=24)
GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


def _user_response(user: dict) -> UserResponse:
    return UserResponse(
        id=str(user["_id"]),
        username=user["username"],
        role=user["role"],
    )


def _create_session(database: Database, user: dict) -> LoginResponse:
    token = secrets.token_urlsafe(32)
    database["sessions"].insert_one(
        {
            "token_hash": token_digest(token),
            "user_id": str(user["_id"]),
            "expires_at": datetime.now(timezone.utc) + SESSION_LIFETIME,
        }
    )
    return LoginResponse(access_token=token, user=_user_response(user))


def _google_client_id() -> str:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in is not configured on this server.",
        )
    return client_id


def _google_admin_emails() -> set[str]:
    raw = os.getenv("GOOGLE_ADMIN_EMAILS", "")
    return {
        item.strip().lower()
        for item in raw.split(",")
        if item.strip()
    }


def _verify_google_credential(credential: str) -> dict[str, str]:
    client_id = _google_client_id()
    query = urlencode({"id_token": credential})
    try:
        with urlopen(f"{GOOGLE_TOKENINFO_URL}?{query}", timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = "Google sign-in could not be verified."
        try:
            body = json.loads(error.read().decode("utf-8"))
            if isinstance(body, dict) and body.get("error_description"):
                detail = "Google sign-in token is invalid or expired."
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
        ) from error
    except (URLError, TimeoutError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in is temporarily unavailable.",
        ) from error

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google sign-in token is invalid.",
        )

    audience = str(payload.get("aud") or "")
    issuer = str(payload.get("iss") or "")
    email = str(payload.get("email") or "").strip().lower()
    email_verified = str(payload.get("email_verified") or "").lower() == "true"
    sub = str(payload.get("sub") or "").strip()

    if audience != client_id or issuer not in GOOGLE_ISSUERS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google sign-in token is not valid for this app.",
        )
    if not sub or not email or not email_verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email must be verified.",
        )

    return {
        "sub": sub,
        "email": email,
        "name": str(payload.get("name") or "").strip(),
        "picture": str(payload.get("picture") or "").strip(),
    }


def _sanitize_username_base(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "-", value).strip(" ._-")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        cleaned = "google-user"
    if not re.match(r"^[A-Za-z0-9]", cleaned):
        cleaned = f"u-{cleaned}"
    return cleaned[:24] or "google-user"


def _unique_username(database: Database, email: str) -> str:
    base = _sanitize_username_base(email.split("@", 1)[0])
    candidate = base[:32]
    suffix = 2
    while database["users"].find_one(
        {"username_normalized": normalize_username(candidate)},
        {"_id": 1},
    ):
        tail = f"-{suffix}"
        candidate = f"{base[: max(3, 32 - len(tail))]}{tail}"
        suffix += 1
    return candidate


def _detach_google_identity(users, user_id, *, keep_email: bool = False) -> None:
    unset = {"google_sub": "", "auth_provider": ""}
    if not keep_email:
        unset["email"] = ""
        unset["email_normalized"] = ""
    users.update_one({"_id": user_id}, {"$unset": unset, "$set": {"updated_at": datetime.now(timezone.utc)}})


def _find_or_create_google_user(database: Database, identity: dict[str, str]) -> dict:
    users = database["users"]
    now = datetime.now(timezone.utc)
    admin_emails = _google_admin_emails()
    is_admin_email = identity["email"] in admin_emails

    by_sub = users.find_one({"google_sub": identity["sub"]})
    by_email = users.find_one({"email_normalized": identity["email"]})

    if is_admin_email:
        admin_username = normalize_username(os.getenv("ADMIN_USERNAME", "Admin"))
        admin_user = users.find_one({"username_normalized": admin_username, "role": "admin"})
        if admin_user is None:
            admin_user = users.find_one({"email_normalized": identity["email"], "role": "admin"})
        if admin_user is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin Google sign-in is configured, but no admin account was found.",
            )
        if not admin_user.get("is_active", True):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Your account is unavailable. Contact an administrator.",
            )

        # Remove Google identity from any duplicate non-admin account so the
        # same Google account cannot log in as both user and admin.
        for candidate in (by_sub, by_email):
            if not candidate or candidate["_id"] == admin_user["_id"]:
                continue
            if candidate.get("role") != "admin":
                users.delete_one({"_id": candidate["_id"], "role": {"$ne": "admin"}})
            else:
                _detach_google_identity(users, candidate["_id"])

        users.update_one(
            {"_id": admin_user["_id"]},
            {
                "$set": {
                    "google_sub": identity["sub"],
                    "email": identity["email"],
                    "email_normalized": identity["email"],
                    "auth_provider": "local+google",
                    "name": identity.get("name") or admin_user.get("name", ""),
                    "picture": identity.get("picture") or admin_user.get("picture", ""),
                    "updated_at": now,
                }
            },
        )
        linked = users.find_one({"_id": admin_user["_id"]})
        return linked or admin_user

    user = users.find_one({"google_sub": identity["sub"], "is_active": True})
    if user is not None:
        # If this Google account was previously linked but is now configured as
        # non-admin, keep normal sign-in; admin mapping is handled above.
        return user

    existing = users.find_one({"email_normalized": identity["email"]})
    if existing is not None:
        if not existing.get("is_active", True):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Your account is unavailable. Contact an administrator.",
            )
        # Never promote to admin through auto-linking; only GOOGLE_ADMIN_EMAILS does that.
        if existing.get("role") == "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This Google account matches an admin account. Ask an administrator to link Google sign-in.",
            )
        users.update_one(
            {"_id": existing["_id"]},
            {
                "$set": {
                    "google_sub": identity["sub"],
                    "email": identity["email"],
                    "email_normalized": identity["email"],
                    "auth_provider": existing.get("auth_provider") or "google",
                    "name": identity.get("name") or existing.get("name", ""),
                    "picture": identity.get("picture") or existing.get("picture", ""),
                    "updated_at": now,
                }
            },
        )
        return users.find_one({"_id": existing["_id"]}) or existing

    username = _unique_username(database, identity["email"])
    user = {
        "username": username,
        "username_normalized": normalize_username(username),
        "password_hash": None,
        "role": "user",
        "is_active": True,
        "email": identity["email"],
        "email_normalized": identity["email"],
        "google_sub": identity["sub"],
        "auth_provider": "google",
        "name": identity.get("name") or "",
        "picture": identity.get("picture") or "",
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = users.insert_one(user)
    except DuplicateKeyError:
        user = users.find_one({"google_sub": identity["sub"], "is_active": True})
        if user is None:
            user = users.find_one({"email_normalized": identity["email"], "is_active": True})
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unable to sign in with Google. Please try again.",
            )
        return user
    user["_id"] = result.inserted_id
    return user


@router.post("/signup", response_model=UserResponse, status_code=201)
def signup(
    request: SignupRequest,
    database: Database = Depends(get_database),
) -> UserResponse:
    user = {
        "username": request.username,
        "username_normalized": normalize_username(request.username),
        "password_hash": hash_password(request.password),
        "role": "user",
        "is_active": True,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        result = database["users"].insert_one(user)
    except DuplicateKeyError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username is already registered.",
        ) from error

    user["_id"] = result.inserted_id
    return _user_response(user)


@router.post("/login", response_model=LoginResponse)
def login(
    request: LoginRequest,
    database: Database = Depends(get_database),
) -> LoginResponse:
    user = database["users"].find_one(
        {
            "username_normalized": normalize_username(request.username),
            "is_active": True,
        }
    )
    if user is None or not verify_password(
        request.password,
        user.get("password_hash") or "",
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    account_type = request.account_type
    actual_role = str(user.get("role") or "user")
    if actual_role != account_type:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Administrator credentials are only valid in the Administrator sign-in."
                if account_type == "user"
                else "Use the User sign-in for a non-administrator account."
            ),
        )
    return _create_session(database, user)


@router.post("/google", response_model=LoginResponse)
def login_with_google(
    request: GoogleLoginRequest,
    database: Database = Depends(get_database),
) -> LoginResponse:
    identity = _verify_google_credential(request.credential)
    user = _find_or_create_google_user(database, identity)
    actual_role = str(user.get("role") or "user")
    if actual_role != request.account_type:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sign in using the account type that matches this Google account.",
        )
    return _create_session(database, user)


@router.get("/me", response_model=UserResponse)
def current_user(
    user: dict = Depends(get_current_user),
) -> UserResponse:
    return UserResponse(id=user["id"], username=user["username"], role=user["role"])


@router.post("/logout", status_code=204)
def logout(
    credentials: str = Depends(get_session_credentials),
    database: Database = Depends(get_database),
) -> None:
    database["sessions"].delete_one({"token_hash": token_digest(credentials)})
