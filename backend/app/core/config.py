from functools import lru_cache
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Application settings loaded from environment variables."""

    def __init__(self) -> None:
        self.supabase_url: str = os.getenv("SUPABASE_URL", "").strip()
        self.supabase_anon_key: str = (
            os.getenv("SUPABASE_ANON_KEY", "").strip()
            or os.getenv("SUPABASE_KEY", "").strip()
        )
        self.supabase_service_role_key: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        self.events_table: str = os.getenv("SUPABASE_EVENTS_TABLE", "events").strip() or "events"
        self.profiles_table: str = os.getenv("SUPABASE_PROFILES_TABLE", "profiles").strip() or "profiles"
        raw_origins = os.getenv("CORS_ORIGINS", "*").strip()
        self.cors_origins: list[str] = (
            [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
            if raw_origins
            else ["*"]
        )

    def __repr__(self) -> str:
        # Never expose secrets in logs or tracebacks.
        return (
            f"Settings(events_table={self.events_table!r}, "
            f"profiles_table={self.profiles_table!r}, "
            f"cors_origins={self.cors_origins!r})"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
