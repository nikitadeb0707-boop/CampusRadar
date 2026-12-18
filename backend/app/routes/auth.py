from fastapi import APIRouter, Depends, Response, status
from supabase import Client

from app.core.config import Settings, get_settings
from app.core.db import create_supabase_auth_client
from app.models.schema import (
    AuthResponse,
    LoginRequest,
    LoginResponse,
    SignupPendingResponse,
    SignupRequest,
)
from app.services.auth_service import authenticate_student, signup_student

router = APIRouter(tags=["auth"])


@router.post("/login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
def login(
    payload: LoginRequest,
    supabase: Client = Depends(create_supabase_auth_client),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """Authenticate a student using Supabase Auth and return their access token and profile."""
    return authenticate_student(
        supabase=supabase,
        profiles_table=settings.profiles_table,
        email=payload.email,
        password=payload.password,
    )


@router.post(
    "/signup",
    response_model=AuthResponse | SignupPendingResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_201_CREATED: {"model": AuthResponse},
        status.HTTP_202_ACCEPTED: {"model": SignupPendingResponse},
    },
)
def signup(
    payload: SignupRequest,
    response: Response,
    supabase: Client = Depends(create_supabase_auth_client),
    settings: Settings = Depends(get_settings),
) -> AuthResponse | SignupPendingResponse:
    """Register a new student account via Supabase Auth."""
    result = signup_student(
        supabase=supabase,
        profiles_table=settings.profiles_table,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        college=payload.college,
        grad_year=payload.grad_year,
    )
    if isinstance(result, SignupPendingResponse):
        response.status_code = status.HTTP_202_ACCEPTED
    return result
