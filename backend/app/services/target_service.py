"""Business logic for Target registry and lifecycle management."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.exceptions import AppError, AuthorizationError, ConflictError, NotFoundError
from app.models.audit_log import AuditOutcome
from app.models.target import Target, TargetStatus, TargetType
from app.models.user import User
from app.repositories.scope_policy_repository import ScopePolicyRepository
from app.repositories.target_repository import TargetRepository
from app.schemas.scope_policy import ScopePolicySummary
from app.schemas.target import (
    PaginatedTargetsResponse,
    TargetCreate,
    TargetDetailRead,
    TargetRead,
    TargetUpdate,
)
from app.services.audit_service import AuditService


class TargetService:
    """Manages authorized isolated lab target metadata and explicit lifecycle state."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.targets = TargetRepository(db)
        self.policies = ScopePolicyRepository(db)
        self.audit = audit_service or AuditService(db)

    def list_targets(
        self,
        *,
        status: TargetStatus | None = None,
        target_type: TargetType | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedTargetsResponse:
        """Return paginated targets matching optional filters."""
        items, total = self.targets.list_targets(
            workspace_id=self.workspace_id,
            status=status,
            target_type=target_type,
            search=search,
            limit=limit,
            offset=offset,
        )
        return PaginatedTargetsResponse(
            items=[TargetRead.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    def get_target(self, target_id: UUID) -> Target:
        """Fetch a target or raise NotFoundError."""
        target = self.targets.get_by_id(target_id, workspace_id=self.workspace_id)
        if target is None:
            raise NotFoundError("Target not found.")
        return target

    def get_target_detail(self, target_id: UUID) -> TargetDetailRead:
        """Fetch target details along with its active scope policy summary, if any."""
        target = self.get_target(target_id)
        active_policy = (
            self.policies.get_active_for_target(
                target.id,
                workspace_id=self.workspace_id,
            )
            if self.workspace_id is not None
            else None
        )
        detail = TargetDetailRead.model_validate(target)
        detail.active_scope_policy = (
            ScopePolicySummary.model_validate(active_policy) if active_policy else None
        )
        return detail

    def create_target(self, payload: TargetCreate, actor: User) -> Target:
        """Register a new draft target (never implies network permission)."""
        if self.workspace_id is None:
            raise AuthorizationError("An active workspace is required.")
        if self.targets.get_by_name_ci(
            payload.name,
            workspace_id=self.workspace_id,
        ) is not None:
            raise ConflictError("A target with this name already exists.")

        target = self.targets.create(
            workspace_id=self.workspace_id,
            name=payload.name,
            description=payload.description,
            target_type=payload.target_type,
            base_url=payload.base_url,
            lab_reference=payload.lab_reference,
            authorization_reference=payload.authorization_reference,
            authorization_confirmed=payload.authorization_confirmed,
            created_by=actor.id,
        )
        self.audit.record_event(
            event_type="target.created",
            resource_type="target",
            resource_id=str(target.id),
            action="create",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "name": target.name,
                "target_type": target.target_type.value,
                "lab_reference": target.lab_reference,
                "authorization_confirmed": target.authorization_confirmed,
            },
            strict=True,
        )
        self.db.refresh(target)
        return target

    def update_target(self, target_id: UUID, payload: TargetUpdate, actor: User) -> Target:
        """Update target metadata while preserving lifecycle invariants."""
        target = self.get_target(target_id)
        if target.status == TargetStatus.ARCHIVED:
            raise ConflictError("Archived targets cannot be modified.")

        if payload.authorization_confirmed is False and target.status == TargetStatus.ACTIVE:
            raise ConflictError("Deactivate target before revoking authorization confirmation.")

        if payload.name is not None and payload.name.lower() != target.name.lower():
            existing = self.targets.get_by_name_ci(
                payload.name,
                workspace_id=self.workspace_id,
            )
            if existing is not None and existing.id != target.id:
                raise ConflictError("A target with this name already exists.")

        updated_fields: list[str] = []
        for field_name in (
            "name",
            "description",
            "target_type",
            "base_url",
            "lab_reference",
            "authorization_reference",
            "authorization_confirmed",
        ):
            new_val = getattr(payload, field_name)
            if new_val is not None:
                setattr(target, field_name, new_val)
                updated_fields.append(field_name)

        target.updated_by = actor.id
        self.targets.save(target)
        self.audit.record_event(
            event_type="target.updated",
            resource_type="target",
            resource_id=str(target.id),
            action="update",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"updated_fields": updated_fields},
            strict=True,
        )
        self.db.refresh(target)
        return target

    def activate_target(self, target_id: UUID, actor: User, note: str | None = None) -> Target:
        """Activate a draft or inactive target after verifying authorization confirmation."""
        target = self.get_target(target_id)
        if target.status == TargetStatus.ARCHIVED:
            raise ConflictError("Archived targets cannot be activated.")
        if target.status == TargetStatus.ACTIVE:
            raise ConflictError("Target is already active.")
        if not target.authorization_confirmed:
            self.audit.record_event(
                event_type="target.activate_denied",
                resource_type="target",
                resource_id=str(target.id),
                action="activate",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"reason": "authorization_not_confirmed"},
            )
            raise AppError(
                "Explicit authorization confirmation is required before activating a target.",
                code="authorization_not_confirmed",
                status_code=400,
            )

        target.status = TargetStatus.ACTIVE
        target.updated_by = actor.id
        self.targets.save(target)
        self.audit.record_event(
            event_type="target.activated",
            resource_type="target",
            resource_id=str(target.id),
            action="activate",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"note": note} if note else {},
            strict=True,
        )
        self.db.refresh(target)
        return target

    def deactivate_target(self, target_id: UUID, actor: User, note: str | None = None) -> Target:
        """Deactivate an active target."""
        target = self.get_target(target_id)
        if target.status != TargetStatus.ACTIVE:
            raise ConflictError("Only active targets can be deactivated.")

        target.status = TargetStatus.INACTIVE
        target.updated_by = actor.id
        self.targets.save(target)
        self.audit.record_event(
            event_type="target.deactivated",
            resource_type="target",
            resource_id=str(target.id),
            action="deactivate",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"note": note} if note else {},
            strict=True,
        )
        self.db.refresh(target)
        return target

    def archive_target(self, target_id: UUID, actor: User, note: str | None = None) -> Target:
        """Archive a draft or inactive target."""
        target = self.get_target(target_id)
        if target.status == TargetStatus.ACTIVE:
            raise ConflictError("Deactivate an active target before archiving it.")
        if target.status == TargetStatus.ARCHIVED:
            raise ConflictError("Target is already archived.")

        target.status = TargetStatus.ARCHIVED
        target.updated_by = actor.id
        self.targets.save(target)
        self.audit.record_event(
            event_type="target.archived",
            resource_type="target",
            resource_id=str(target.id),
            action="archive",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"note": note} if note else {},
            strict=True,
        )
        self.db.refresh(target)
        return target
