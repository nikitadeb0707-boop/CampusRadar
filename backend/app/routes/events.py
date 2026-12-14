import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AfterValidator
from supabase import Client

from app.core.config import Settings, get_settings
from app.core.db import get_supabase_client
from app.models.schema import ALLOWED_CATEGORIES, EventResponse
from app.services.event_service import fetch_active_events

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/events", tags=["events"])


def _validate_non_blank(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        raise ValueError("Search query must not be empty.")
    return stripped


def _validate_category(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    normalized = value.strip().lower()
    if normalized not in ALLOWED_CATEGORIES:
        allowed = ", ".join(ALLOWED_CATEGORIES)
        raise ValueError(f"Unsupported category. Allowed values: {allowed}.")
    return normalized


SearchQuery = Annotated[
    Optional[str],
    Query(
        min_length=1,
        description="Case-insensitive substring match across title and description.",
    ),
    AfterValidator(_validate_non_blank),
]

CategoryQuery = Annotated[
    Optional[str],
    Query(
        description="Case-insensitive exact match: hackathon, internship, or quiz.",
    ),
    AfterValidator(_validate_category),
]


@router.get("", response_model=list[EventResponse], status_code=status.HTTP_200_OK)
def get_events(
    category: CategoryQuery = None,
    search: SearchQuery = None,
    supabase: Client = Depends(get_supabase_client),
    settings: Settings = Depends(get_settings),
) -> list[EventResponse]:
    """Fetch active, non-expired campus events with optional category and search filters."""
    try:
        return fetch_active_events(
            supabase=supabase,
            table_name=settings.events_table,
            category=category,
            search=search,
        )
    except Exception as exc:
        logger.error("Failed to fetch events from database (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch events.",
        ) from None
