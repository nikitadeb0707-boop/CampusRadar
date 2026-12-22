from datetime import datetime, timezone

from supabase import Client

from app.models.schema import EventResponse

EVENT_COLUMNS = (
    "id,title,category,description,organizer,"
    "deadline,event_date,registration_url,source_platform"
    "status,submitted_by"
)


def _escape_ilike(value: str) -> str:
    """Escape SQL ILIKE wildcards so user input is matched literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _postgrest_ilike_pattern(value: str) -> str:
    """Build a quoted PostgREST ilike pattern safe against filter syntax chars."""
    escaped = _escape_ilike(value).replace('"', '\\"')
    return f'"%{escaped}%"'


def fetch_active_events(
    supabase: Client,
    table_name: str,
    category: str | None = None,
    search: str | None = None,
) -> list[EventResponse]:
    """Fetch active, non-expired events with optional category and search filters."""
    now_utc_iso = datetime.now(timezone.utc).isoformat()

    query = (
        supabase.table(table_name)
        .select(EVENT_COLUMNS)
        .eq("is_active", True)
        .or_(f"deadline.is.null,deadline.gte.{now_utc_iso}")
    )

    if category is not None:
        query = query.ilike("category", _escape_ilike(category))

    if search is not None:
        pattern = _postgrest_ilike_pattern(search)
        query = query.or_(f"title.ilike.{pattern},description.ilike.{pattern}")

    response = (
        query.order("deadline", desc=False, nullsfirst=False)
        .order("id", desc=False)
        .execute()
    )
    rows = response.data or []
    return [EventResponse.model_validate(row) for row in rows]
