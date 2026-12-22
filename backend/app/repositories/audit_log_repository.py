"""Append-only repository for AuditLog persistence and querying."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog, AuditOutcome


class AuditLogRepository:
    """Append-only data access for audit_logs (no update or delete methods)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        workspace_id: UUID | None = None,
        actor_id: UUID | None,
        actor_email: str | None,
        event_type: str,
        resource_type: str,
        resource_id: str | None,
        action: str,
        outcome: AuditOutcome,
        correlation_id: str,
        metadata_payload: dict[str, Any],
    ) -> AuditLog:
        """Insert a single immutable audit event without committing."""
        entry = AuditLog(
            workspace_id=workspace_id,
            actor_id=actor_id,
            actor_email=actor_email,
            event_type=event_type,
            resource_type=resource_type,
            resource_id=resource_id,
            action=action,
            outcome=outcome,
            correlation_id=correlation_id,
            metadata_payload=metadata_payload,
        )
        self.db.add(entry)
        self.db.flush()
        self.db.refresh(entry)
        return entry

    def find_matching_in_correlation(
        self,
        *,
        workspace_id: UUID | None,
        correlation_id: str,
        event_type: str,
        resource_type: str,
        resource_id: str | None,
        action: str,
        outcome: AuditOutcome,
    ) -> AuditLog | None:
        """Check if an identical event was already recorded for this correlation ID."""
        stmt = select(AuditLog).where(
            AuditLog.workspace_id == workspace_id,
            AuditLog.correlation_id == correlation_id,
            AuditLog.event_type == event_type,
            AuditLog.resource_type == resource_type,
            AuditLog.resource_id == resource_id,
            AuditLog.action == action,
            AuditLog.outcome == outcome,
        )
        return self.db.scalar(stmt)

    def list_events(
        self,
        *,
        workspace_id: UUID | None = None,
        event_type: str | None = None,
        resource_type: str | None = None,
        outcome: AuditOutcome | None = None,
        actor_id: UUID | None = None,
        from_ts: datetime | None = None,
        to_ts: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditLog], int]:
        """Return filtered, paginated audit events ordered newest-first."""
        if workspace_id is None:
            return [], 0
        filters = [AuditLog.workspace_id == workspace_id]
        if event_type:
            filters.append(AuditLog.event_type == event_type)
        if resource_type:
            filters.append(AuditLog.resource_type == resource_type)
        if outcome:
            filters.append(AuditLog.outcome == outcome)
        if actor_id:
            filters.append(AuditLog.actor_id == actor_id)
        if from_ts:
            filters.append(AuditLog.created_at >= from_ts)
        if to_ts:
            filters.append(AuditLog.created_at <= to_ts)

        total_stmt = select(func.count()).select_from(AuditLog).where(*filters)
        total = int(self.db.scalar(total_stmt) or 0)

        items_stmt = (
            select(AuditLog)
            .where(*filters)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(items_stmt).all())
        return items, total
