"""Signup, login, and session endpoints."""
from __future__ import annotations

import hashlib
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from backend.auth import (
    create_session,
    get_current_user,
    hash_password,
    normalize_username,
    public_user,
    verify_password,
)
from backend.database import get_database

router = APIRouter(prefix="/api/auth", tags=["authentication"])
_bearer = HTTPBearer(auto_error=False)


class CredentialsRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class SignupRequest(CredentialsRequest):
    password: str = Field(min_length=8, max_length=256)


@router.post("/signup", status_code=201)
def signup(
    credentials: SignupRequest,
    database: Database[dict[str, Any]] = Depends(get_database),
) -> dict[str, str]:
    username = credentials.username.strip()
    username_normalized = normalize_username(username)
    if not username_normalized:
        raise HTTPException(status_code=422, detail="Username cannot be blank.")
    try:
        database["users"].insert_one(
            {
                "username": username,
                "username_normalized": username_normalized,
                "password_hash": hash_password(credentials.password),
                "role": "user",
            }
        )
    except DuplicateKeyError as error:
        raise HTTPException(status_code=409, detail="Username is already registered.") from error
    return {"message": "Account created. Sign in to continue."}


@router.post("/login")
def login(
    credentials: CredentialsRequest,
    database: Database[dict[str, Any]] = Depends(get_database),
) -> dict[str, Any]:
    username = credentials.username.strip()
    user = database["users"].find_one(
        {"username_normalized": normalize_username(username)}
    )
    if user is None or not verify_password(
        credentials.password, user.get("password_hash", "")
    ):
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    token = create_session(database, user["_id"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": public_user(user),
    }


@router.get("/me")
def get_me(user: dict[str, str] = Depends(get_current_user)) -> dict[str, str]:
    return user


@router.post("/logout")
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    database: Database[dict[str, Any]] = Depends(get_database),
) -> dict[str, str]:
    if credentials is None or credentials.scheme.casefold() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token_hash = hashlib.sha256(credentials.credentials.encode("utf-8")).hexdigest()
    result = database["sessions"].delete_one({"token_hash": token_hash})
    if result.deleted_count == 0:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    return {"message": "Logged out."}
