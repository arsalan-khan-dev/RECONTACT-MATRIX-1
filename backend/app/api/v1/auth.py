"""Authentication API v1 endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import get_auth_service, get_current_user
from app.models.user import User
from app.schemas.auth import AuthConfigRead, LoginRequest, RegisterRequest, TokenResponse
from app.schemas.user import UserRead
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.get("/config", response_model=AuthConfigRead)
def get_auth_config(
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthConfigRead:
    return AuthConfigRead(
        dev_registration_enabled=(
            auth_service.settings.APP_ENV in ("development", "test")
            and auth_service.settings.ALLOW_DEV_REGISTRATION
        ),
        initial_admin_required=auth_service.initial_admin_required(),
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TokenResponse:
    """Authenticate an operator with email and password."""
    return auth_service.login(payload)


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserRead:
    """Create a user when ALLOW_DEV_REGISTRATION is enabled."""
    user = auth_service.register_dev_user(payload)
    return UserRead.model_validate(user)


@router.get("/me", response_model=UserRead)
def read_current_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserRead:
    """Return the authenticated operator profile."""
    return UserRead.model_validate(current_user)
