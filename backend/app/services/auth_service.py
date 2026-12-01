"""Authentication and user onboarding business logic."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, AuthorizationError, ConflictError
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.user import UserRead

logger = get_logger(__name__)


class AuthService:
    """Coordinates authentication, token issuance, and dev registration."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.users = UserRepository(db)
        self.settings = settings

    def register_dev_user(self, payload: RegisterRequest) -> User:
        """Register a user only when dev registration is explicitly enabled."""
        if not self.settings.ALLOW_DEV_REGISTRATION:
            raise AuthorizationError("User self-registration is disabled in this environment.")

        existing = self.users.get_by_email(payload.email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        # First account in a fresh dev database becomes admin; subsequent accounts are analysts.
        assigned_role = (
            UserRole.ADMIN if self.users.count_users() == 0 else UserRole.ANALYST
        )
        user = self.users.create(
            email=payload.email,
            full_name=payload.full_name,
            hashed_password=hash_password(payload.password),
            role=assigned_role,
        )
        logger.info("user_registered", user_id=str(user.id), role=user.role.value)
        return user

    def login(self, payload: LoginRequest) -> TokenResponse:
        """Verify credentials and issue a signed JWT access token."""
        user = self.users.get_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.hashed_password):
            logger.warning("login_failed", email=payload.email)
            raise AuthenticationError("Invalid email or password.")

        if not user.is_active:
            logger.warning("login_inactive_user", user_id=str(user.id))
            raise AuthenticationError("Account is disabled.")

        user = self.users.update_last_login(user)
        token, expires_in = create_access_token(
            subject=user.id,
            role=user.role.value,
            settings=self.settings,
        )
        logger.info("login_succeeded", user_id=str(user.id), role=user.role.value)
        return TokenResponse(
            access_token=token,
            expires_in=expires_in,
            user=UserRead.model_validate(user),
        )

    def resolve_user_from_token(self, token: str) -> User:
        """Validate a bearer JWT and return the active User entity."""
        claims = decode_access_token(token, self.settings)
        try:
            user_id = UUID(str(claims["sub"]))
        except ValueError as exc:
            raise AuthenticationError("Invalid authentication subject.") from exc

        user = self.users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Authenticated user no longer exists or is inactive.")
        return user
