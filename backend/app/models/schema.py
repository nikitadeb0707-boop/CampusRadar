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


class LoginRequest(BaseModel):
    """Student login credentials payload."""

    email: str
    password: str = Field(min_length=8)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_and_validate_email(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("Email must be a string.")
        normalized = value.strip().lower()
        if not normalized or not _EMAIL_PATTERN.match(normalized):
            raise ValueError("Invalid email address.")
        local, domain = normalized.split("@", 1)
        if domain.startswith(".") or domain.endswith(".") or ".." in domain or ".." in local:
            raise ValueError("Invalid email address.")
        return normalized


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
