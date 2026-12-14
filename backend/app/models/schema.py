from datetime import datetime
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

ALLOWED_CATEGORIES: tuple[str, ...] = ("hackathon", "internship", "quiz")

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class EventResponse(BaseModel):
    """Public representation of an active campus event."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    category: str
    description: str | None = None
    organizer: str | None = None
    deadline: datetime | None = None
    event_date: datetime | None = None
    registration_url: str | None = None
    source_platform: str | None = None


def _normalize_and_validate_email(value: object) -> str:
    """Validate and normalize an email address to stripped lowercase."""
    if not isinstance(value, str):
        raise ValueError("Email must be a string.")
    normalized = value.strip().lower()
    if not normalized or not _EMAIL_PATTERN.match(normalized):
        raise ValueError("Invalid email address.")
    local, domain = normalized.split("@", 1)
    if domain.startswith(".") or domain.endswith(".") or ".." in domain or ".." in local:
        raise ValueError("Invalid email address.")
    return normalized


class LoginRequest(BaseModel):
    """Student login credentials payload."""

    email: str
    password: str = Field(min_length=8)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_and_validate_email(cls, value: object) -> str:
        return _normalize_and_validate_email(value)


class SignupRequest(BaseModel):
    """Student registration payload."""

    email: str
    password: str = Field(min_length=8)
    full_name: str
    college: str | None = None
    grad_year: int | None = None

    @field_validator("email", mode="before")
    @classmethod
    def normalize_and_validate_email(cls, value: object) -> str:
        return _normalize_and_validate_email(value)

    @field_validator("full_name", mode="before")
    @classmethod
    def validate_full_name(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("Full name must be a string.")
        stripped = value.strip()
        if not stripped:
            raise ValueError("Full name cannot be empty.")
        return stripped

    @field_validator("college", mode="before")
    @classmethod
    def normalize_college(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("College must be a string.")
        stripped = value.strip()
        return stripped or None

    @field_validator("grad_year", mode="before")
    @classmethod
    def validate_grad_year(cls, value: object) -> int | None:
        if value is None:
            return None
        if isinstance(value, bool):
            raise ValueError("Graduation year must be an integer.")
        return value


class UserProfile(BaseModel):
    """Authenticated student profile returned on login."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str | None = None
    college: str | None = None
    grad_year: int | None = None
    role: str | None = None


class LoginResponse(BaseModel):
    """Login response containing the Supabase-issued access token and user profile."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserProfile


class AuthResponse(BaseModel):
    """Signup response containing Supabase-issued tokens and user profile."""

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserProfile


class SignupPendingResponse(BaseModel):
    """Signup response when email confirmation is required before login."""

    message: str
