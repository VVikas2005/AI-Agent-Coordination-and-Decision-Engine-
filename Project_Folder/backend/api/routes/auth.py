import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from backend.api.schemas.auth import (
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
        user["password_hash"],
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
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
