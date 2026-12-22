"""Centralized append-only audit logging service."""

from typing import Any
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.correlation import get_correlation_id, normalize_or_generate_correlation_id
from app.core.exceptions import AuditPersistenceError
from app.core.logging import get_logger
from app.core.sanitization import sanitize_mapping
from app.models.audit_log import AuditLog, AuditOutcome
from app.models.user import User
from app.repositories.audit_log_repository import AuditLogRepository

logger = get_logger(__name__)


class AuditService:
    """Records sanitized, correlation-linked audit events without mutation support."""

    def __init__(self, db: Session, workspace_id: UUID | None = None) -> None:
        self.db = db
        self.repo = AuditLogRepository(db)
        self.workspace_id = workspace_id

    def record_event(
        self,
        *,
        event_type: str,
        resource_type: str,
        action: str,
        outcome: AuditOutcome,
        actor: User | None = None,
        actor_id: UUID | None = None,
        actor_email: str | None = None,
        workspace_id: UUID | None = None,
        resource_id: str | None = None,
        correlation_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        deduplicate: bool = False,
        strict: bool = False,
    ) -> AuditLog | None:
        """Persist a sanitized audit event.

        When strict=False (default), persistence failures are logged without crashing
        the caller. When strict=True, persistence failures roll back and raise
        AuditPersistenceError so security-sensitive operations fail closed.
        """
        resolved_actor_id = actor.id if actor is not None else actor_id
        resolved_actor_email = actor.email if actor is not None else actor_email
        resolved_workspace_id = workspace_id or self.workspace_id
        resolved_corr_id = (
            normalize_or_generate_correlation_id(correlation_id)
            if correlation_id is not None
            else get_correlation_id()
        )
        sanitized_meta = sanitize_mapping(metadata or {})

        try:
            if deduplicate:
                existing = self.repo.find_matching_in_correlation(
                    workspace_id=resolved_workspace_id,
                    correlation_id=resolved_corr_id,
                    event_type=event_type,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    action=action,
                    outcome=outcome,
                )
                if existing is not None:
                    return existing

            return self.repo.create(
                workspace_id=resolved_workspace_id,
                actor_id=resolved_actor_id,
                actor_email=resolved_actor_email[:255] if resolved_actor_email else None,
                event_type=event_type[:80],
                resource_type=resource_type[:50],
                resource_id=resource_id[:64] if resource_id else None,
                action=action[:64],
                outcome=outcome,
                correlation_id=resolved_corr_id[:64],
                metadata_payload=sanitized_meta,
            )
        except SQLAlchemyError as exc:
            self.db.rollback()
            logger.error(
                "audit_persistence_failed",
                event_type=event_type,
                resource_type=resource_type,
                action=action,
                outcome=outcome.value,
                error_type=type(exc).__name__,
            )
            if strict:
                raise AuditPersistenceError() from exc
            return None
