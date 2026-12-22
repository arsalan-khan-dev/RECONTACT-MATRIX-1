"""Authentication and user onboarding business logic with audit integration."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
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
from app.models.audit_log import AuditOutcome
from app.models.bootstrap_state import BootstrapState
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    InitialAdminBootstrapRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.user import UserRead
from app.services.audit_service import AuditService

logger = get_logger(__name__)


class AuthService:
    """Coordinates authentication, token issuance, dev registration, and audit events."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        audit_service: AuditService | None = None,
    ) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.settings = settings
        self.audit = audit_service or AuditService(db)

    def register_dev_user(self, payload: RegisterRequest) -> User:
        """Register a user only when dev registration is explicitly enabled."""
        if self.settings.APP_ENV == "production":
            self.audit.record_event(
                event_type="auth.register.denied",
                resource_type="auth",
                action="register",
                outcome=AuditOutcome.DENIED,
                actor_email=payload.email,
                metadata={"reason": "production_environment"},
                strict=True,
            )
            raise AuthorizationError("User self-registration is disabled in production.")
        if not self.settings.ALLOW_DEV_REGISTRATION:
            self.audit.record_event(
                event_type="auth.register.denied",
                resource_type="auth",
                action="register",
                outcome=AuditOutcome.DENIED,
                actor_email=payload.email,
                metadata={"reason": "dev_registration_disabled"},
                strict=True,
            )
            raise AuthorizationError("User self-registration is disabled in this environment.")

        existing = self.users.get_by_email(payload.email)
        if existing is not None:
            self.audit.record_event(
                event_type="auth.register.failed",
                resource_type="auth",
                action="register",
                outcome=AuditOutcome.FAILURE,
                actor_email=payload.email,
                metadata={"reason": "duplicate_email"},
                strict=True,
            )
            raise ConflictError("An account with this email already exists.")

        user = self.users.create(
            email=payload.email,
            full_name=payload.full_name,
            hashed_password=hash_password(payload.password),
            role=UserRole.ANALYST,
        )
        self.audit.record_event(
            event_type="auth.register.succeeded",
            resource_type="user",
            resource_id=str(user.id),
            action="register",
            outcome=AuditOutcome.SUCCESS,
            actor=user,
            metadata={"assigned_role": user.role.value},
            strict=True,
        )
        logger.info("user_registered", user_id=str(user.id), role=user.role.value)
        return user

    def initial_admin_required(self) -> bool:
        state = self.db.get(BootstrapState, 1)
        if state is not None and state.initial_admin_id is not None:
            return False
        stmt = select(User).where(User.role == UserRole.ADMIN, User.is_active.is_(True))
        return self.db.scalar(stmt.limit(1)) is None

    def bootstrap_initial_admin(
        self,
        payload: InitialAdminBootstrapRequest,
    ) -> User:
        state = self.db.scalar(
            select(BootstrapState).where(BootstrapState.id == 1).with_for_update()
        )
        if state is None:
            state = BootstrapState(id=1)
            self.db.add(state)
            self.db.flush()
        if state.initial_admin_id is not None:
            raise ConflictError("Initial administrator bootstrap has already completed.")
        existing_admin = self.db.scalar(
            select(User).where(User.role == UserRole.ADMIN, User.is_active.is_(True)).limit(1)
        )
        if existing_admin is not None:
            raise ConflictError("An active administrator already exists.")
        if self.users.get_by_email(payload.email) is not None:
            raise ConflictError("An account with this email already exists.")

        user = self.users.create(
            email=payload.email,
            full_name=payload.full_name,
            hashed_password=hash_password(payload.password),
            role=UserRole.ADMIN,
        )
        state.initial_admin_id = user.id
        state.bootstrapped_at = datetime.now(UTC)
        self.db.add(state)
        self.db.flush()
        self.audit.record_event(
            event_type="auth.bootstrap.succeeded",
            resource_type="user",
            resource_id=str(user.id),
            action="bootstrap",
            outcome=AuditOutcome.SUCCESS,
            actor=user,
            metadata={"method": "cli"},
            strict=True,
        )
        self.db.flush()
        return user

    def login(self, payload: LoginRequest) -> TokenResponse:
        """Verify credentials and issue a signed JWT access token."""
        user = self.users.get_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.hashed_password):
            self.audit.record_event(
                event_type="auth.login.failed",
                resource_type="auth",
                action="login",
                outcome=AuditOutcome.FAILURE,
                actor_email=payload.email,
                metadata={"reason": "invalid_credentials"},
                strict=True,
            )
            logger.warning("login_failed", email=payload.email)
            raise AuthenticationError("Invalid email or password.")

        if not user.is_active:
            self.audit.record_event(
                event_type="auth.login.failed",
                resource_type="auth",
                resource_id=str(user.id),
                action="login",
                outcome=AuditOutcome.FAILURE,
                actor=user,
                metadata={"reason": "inactive_account"},
                strict=True,
            )
            logger.warning("login_inactive_user", user_id=str(user.id))
            raise AuthenticationError("Account is disabled.")

        user = self.users.update_last_login(user)
        token, expires_in = create_access_token(
            subject=user.id,
            role=user.role.value,
            auth_version=user.auth_version,
            settings=self.settings,
        )
        self.audit.record_event(
            event_type="auth.login.succeeded",
            resource_type="auth",
            resource_id=str(user.id),
            action="login",
            outcome=AuditOutcome.SUCCESS,
            actor=user,
            metadata={"role": user.role.value},
            strict=True,
        )
        logger.info("login_succeeded", user_id=str(user.id), role=user.role.value)
        return TokenResponse(
            access_token=token,
            expires_in=expires_in,
            user=UserRead.model_validate(user),
        )

    def resolve_user_from_token(self, token: str) -> User:
        """Validate a bearer JWT and return the active User entity."""
        try:
            claims = decode_access_token(token, self.settings)
        except AuthenticationError:
            self.audit.record_event(
                event_type="auth.token.rejected",
                resource_type="auth",
                action="verify_token",
                outcome=AuditOutcome.FAILURE,
                metadata={"reason": "invalid_or_expired_token"},
                deduplicate=True,
                strict=True,
            )
            raise

        try:
            user_id = UUID(str(claims["sub"]))
        except ValueError as exc:
            self.audit.record_event(
                event_type="auth.token.rejected",
                resource_type="auth",
                action="verify_token",
                outcome=AuditOutcome.FAILURE,
                metadata={"reason": "invalid_subject_claim"},
                deduplicate=True,
                strict=True,
            )
            raise AuthenticationError("Invalid authentication subject.") from exc

        user = self.users.get_by_id(user_id)
        if user is None or not user.is_active:
            self.audit.record_event(
                event_type="auth.token.rejected",
                resource_type="auth",
                resource_id=str(user_id),
                action="verify_token",
                outcome=AuditOutcome.FAILURE,
                metadata={"reason": "user_missing_or_inactive"},
                deduplicate=True,
                strict=True,
            )
            raise AuthenticationError("Authenticated user no longer exists or is inactive.")
        if int(claims.get("auth_version", 0)) != user.auth_version:
            self.audit.record_event(
                event_type="auth.token.rejected",
                resource_type="auth",
                resource_id=str(user.id),
                action="verify_token",
                outcome=AuditOutcome.FAILURE,
                metadata={"reason": "auth_version_mismatch"},
                deduplicate=True,
                strict=True,
            )
            raise AuthenticationError("This authentication session is no longer valid.")
        return user
