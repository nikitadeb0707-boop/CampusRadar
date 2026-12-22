from datetime import datetime, timezone
from supabase import Client
from app.models.schema import EventResponse
from postgrest.types import CountMethod

MAX_PENDING_EVENTS_PER_USER = 3

EVENT_COLUMNS = (
    "id,title,category,description,organizer,"
    "deadline,event_date,registration_url,source_platform,"
    "status,submitted_by"
)

class PendingEventLimitError(Exception):
      """Raised when a user already has the maximum number of pending events."""
def create_user_event(
    supabase: Client,
    table_name: str,
    payload: dict,
    user_id: str,
) -> EventResponse:
    """Create a user-submitted event that starts in pending status."""
    pending_check = (
            supabase.table(table_name)
            .select("id", count= CountMethod.exact)
            .eq("submitted_by", user_id)
            .eq("status", "pending")
            .execute()
        )
    if (pending_check.count or 0) >= MAX_PENDING_EVENTS_PER_USER:
        raise PendingEventLimitError(
            f"You already have {MAX_PENDING_EVENTS_PER_USER} pending events awaiting review."
        )
    record = {
        **payload,
        "status": "pending",
        "is_active": False,
        "source_platform": "user",
        "submitted_by": user_id,
    }
    response = (
        supabase.table(table_name)
        .insert(record)
        .select(EVENT_COLUMNS)
        .execute()
    )
    return EventResponse.model_validate(response.data[0])


def fetch_events_by_status(
    supabase: Client,
    table_name: str,
    status: str | None = None,
) -> list[EventResponse]:
    """Fetch events for mods, optionally filtered by status ('pending', 'approved', 'rejected')."""
    query = supabase.table(table_name).select(EVENT_COLUMNS)
    if status is not None:
        query = query.eq("status", status)

    response = query.order("id", desc=False).execute()
    rows = response.data or []
    return [EventResponse.model_validate(row) for row in rows]


def fetch_event_by_id(
    supabase: Client,
    table_name: str,
    event_id: int,
) -> EventResponse | None:
    """Fetch a single event by ID."""
    response = (
        supabase.table(table_name)
        .select(EVENT_COLUMNS)
        .eq("id", event_id)
        .execute()
    )
    if not response.data:
        return None
    return EventResponse.model_validate(response.data[0])


def update_event(
    supabase: Client,
    table_name: str,
    event_id: int,
    updates: dict,
) -> EventResponse | None:
    """Update event fields or status (approve/reject). Auto-syncs is_active when status changes."""
    if not updates:
        return fetch_event_by_id(supabase, table_name, event_id)

    payload = {**updates}
    if "status" in payload:
        payload["is_active"] = payload["status"] == "approved"

    response = (
        supabase.table(table_name)
        .update(payload)
        .eq("id", event_id)
        .select(EVENT_COLUMNS)
        .execute()
    )
    if not response.data:
        return None
    return EventResponse.model_validate(response.data[0])


def delete_event(
    supabase: Client,
    table_name: str,
    event_id: int,
) -> bool:
    """Permanently delete an event by ID."""
    response = (
        supabase.table(table_name)
        .delete()
        .eq("id", event_id)
        .execute()
    )
    return bool(response.data)