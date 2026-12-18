import logging

from fastapi import HTTPException, status
import httpx
from supabase import Client
from supabase_auth.errors import (
    AuthApiError,
    AuthError,
    AuthInvalidCredentialsError,
    AuthRetryableError,
    AuthWeakPasswordError,
)

from app.models.schema import (
    AuthResponse,
    LoginResponse,
    SignupPendingResponse,
    UserProfile,
)

logger = logging.getLogger(__name__)

PROFILE_COLUMNS = "id,full_name,college,grad_year,role,is_active"


def _fetch_profile_row(
    supabase: Client,
    profiles_table: str,
    access_token: str,
    user_id: str,
    *,
    missing_status_code: int,
) -> dict:
    """Fetch and validate an active user profile row using the user's JWT."""
    try:
        supabase.postgrest.auth(access_token)
        profile_response = (
            supabase.table(profiles_table)
            .select(PROFILE_COLUMNS)
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        logger.error("Failed to fetch user profile (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable.",
        ) from None

    rows = profile_response.data or []
    if not rows:
        raise HTTPException(
            status_code=missing_status_code,
            detail="Account profile not found.",
        )

    profile = rows[0]
    if not profile.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive.",
        )
    return dict(profile)


def _to_user_profile(profile: dict, user: object, fallback_email: str) -> UserProfile:
    """Build UserProfile from a database profile row and auth user."""
    profile_data = dict(profile)
    if not profile_data.get("email"):
        profile_data["email"] = getattr(user, "email", None) or fallback_email
    return UserProfile.model_validate(profile_data)


def _is_duplicate_email_error(exc: AuthApiError) -> bool:
    """Detect whether an AuthApiError indicates an already-registered email."""
    exc_status = getattr(exc, "status", None)
    exc_code = (getattr(exc, "code", None) or "").lower()
    exc_msg = (getattr(exc, "message", None) or str(exc)).lower()
    return (
        exc_code in ("user_already_exists", "email_exists")
        or "already registered" in exc_msg
        or "already exists" in exc_msg
        or exc_status == 409
    )


def authenticate_student(
    supabase: Client,
    profiles_table: str,
    email: str,
    password: str,
) -> LoginResponse:
    """Authenticate a student via Supabase Auth and verify their active profile."""
    try:
        auth_response = supabase.auth.sign_in_with_password(
            {"email": email, "password": password}
        )
    except AuthInvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        ) from None
    except AuthApiError as exc:
        if getattr(exc, "status", None) in (400, 401):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            ) from None
        logger.error("Supabase auth API error (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable.",
        ) from None
    except (AuthRetryableError, AuthError, httpx.HTTPError, OSError, TimeoutError) as exc:
        logger.error("Supabase auth service unavailable (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable.",
        ) from None
    except Exception as exc:
        logger.error("Unexpected auth failure (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable.",
        ) from None

    session = getattr(auth_response, "session", None)
    user = getattr(auth_response, "user", None)
    access_token = getattr(session, "access_token", None) if session is not None else None

    if user is None or not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    profile = _fetch_profile_row(
        supabase=supabase,
        profiles_table=profiles_table,
        access_token=access_token,
        user_id=str(user.id),
        missing_status_code=status.HTTP_403_FORBIDDEN,
    )

    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        user=_to_user_profile(profile, user, email),
    )


def signup_student(
    supabase: Client,
    profiles_table: str,
    email: str,
    password: str,
    full_name: str,
    college: str | None = None,
    grad_year: int | None = None,
) -> AuthResponse | SignupPendingResponse:
    """Register a student via Supabase Auth and return tokens + profile or confirmation notice."""
    metadata: dict[str, str | int] = {"full_name": full_name}
    if college is not None:
        metadata["college"] = college
    if grad_year is not None:
        metadata["grad_year"] = grad_year

    try:
        auth_response = supabase.auth.sign_up(
            {
                "email": email,
                "password": password,
                "options": {"data": metadata},
            }
        )
    except AuthWeakPasswordError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password does not meet security requirements.",
        ) from None
    except AuthApiError as exc:
        exc_status = getattr(exc, "status", None)
        exc_code = (getattr(exc, "code", None) or "").lower()
        logger.warning(
            "Supabase signup rejected (status=%s, code=%s)",
            exc_status,
            exc_code or None,
        )
        if _is_duplicate_email_error(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email is already registered.",
            ) from None
        if exc_code == "weak_password":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Password does not meet security requirements.",
            ) from None
        if exc_code in ("email_address_invalid", "email_address_not_authorized"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Email address is invalid or not allowed.",
            ) from None
        if exc_code in ("signup_disabled", "email_provider_disabled"):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Signups are currently disabled.",
            ) from None
        if exc_status == 429 or exc_code in (
            "over_request_rate_limit",
            "over_email_send_rate_limit",
        ):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many signup attempts. Please try again later.",
            ) from None
        if exc_status in (400, 422):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid signup request.",
            ) from None
        logger.error("Supabase signup API error (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable.",
        ) from None
    except (AuthRetryableError, AuthError, httpx.HTTPError, OSError, TimeoutError) as exc:
        logger.error("Supabase signup service unavailable (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable.",
        ) from None
    except Exception as exc:
        logger.error("Unexpected signup failure (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable.",
        ) from None

    user = getattr(auth_response, "user", None)
    user_id = getattr(user, "id", None) if user is not None else None
    session = getattr(auth_response, "session", None)

    if user is None or not user_id:
        logger.error("Supabase signup returned no user")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable.",
        )

    # When email confirmation is enabled, Supabase may obscure duplicate emails by
    # returning a user with no session and an empty identities list.
    identities = getattr(user, "identities", None)
    if session is None and isinstance(identities, list) and len(identities) == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered.",
        )

    if session is None:
        return SignupPendingResponse(
            message="Signup successful. Please confirm your email before logging in."
        )

    access_token = getattr(session, "access_token", None)
    refresh_token = getattr(session, "refresh_token", None)
    if not access_token or not refresh_token:
        logger.error("Supabase signup returned incomplete session")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable.",
        )

    profile = _fetch_profile_row(
        supabase=supabase,
        profiles_table=profiles_table,
        access_token=access_token,
        user_id=str(user_id),
        missing_status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )

    return AuthResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        user=_to_user_profile(profile, user, email),
    )
