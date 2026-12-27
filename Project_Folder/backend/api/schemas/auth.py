import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SignupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        username = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{2,31}", username):
            raise ValueError(
                "Username must be 3-32 characters using letters, numbers, "
                "spaces, dots, underscores, or hyphens."
            )
        return username


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)
    account_type: Literal["user", "admin"] = "user"


class GoogleLoginRequest(BaseModel):
    credential: str = Field(min_length=1, max_length=4096)
    account_type: Literal["user", "admin"] = "user"


class UserResponse(BaseModel):
    id: str
    username: str
    role: Literal["user", "admin"]


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserResponse
