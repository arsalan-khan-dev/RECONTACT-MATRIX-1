"""Business logic for versioned, deny-by-default ScopePolicy management."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.models.audit_log import AuditOutcome
from app.models.scope_policy import (
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
)
from app.models.target import TargetStatus
from app.models.user import User
from app.repositories.scope_policy_repository import ScopePolicyRepository
from app.repositories.target_repository import TargetRepository
from app.schemas.scope_policy import (
    ScopePolicyCreate,
    ScopePolicyReviewRequest,
    ScopePolicyUpdate,
)
from app.services.audit_service import AuditService


class ScopePolicyService:
    """Manages scope policy drafts, versioning, admin review, revocation, and disablement."""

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

    def get_policy(self, policy_id: UUID) -> ScopePolicy:
        """Fetch a scope policy or raise NotFoundError."""
        policy = self.policies.get_by_id(policy_id, workspace_id=self.workspace_id)
        if policy is None:
            raise NotFoundError("Scope policy not found.")
        return policy

    def list_policies_for_target(
        self, target_id: UUID, *, limit: int = 50, offset: int = 0
    ) -> list[ScopePolicy]:
        """List all scope policy versions for a target."""
        if self.targets.get_by_id(target_id, workspace_id=self.workspace_id) is None:
            raise NotFoundError("Target not found.")
        return self.policies.list_for_target(
            target_id,
            workspace_id=self.workspace_id,
            limit=limit,
            offset=offset,
        )

    def create_draft(self, target_id: UUID, payload: ScopePolicyCreate, actor: User) -> ScopePolicy:
        """Create a new pending_review/draft ScopePolicy version for a target."""
        target = self.targets.get_by_id(target_id, workspace_id=self.workspace_id)
        if target is None:
            raise NotFoundError("Target not found.")
        if target.status == TargetStatus.ARCHIVED:
            raise ConflictError("Cannot create scope policies for an archived target.")

        next_version = self.policies.get_max_version_for_target(
            target_id, workspace_id=self.workspace_id
        ) + 1
        policy = self.policies.create(
            workspace_id=self.workspace_id,
            target_id=target_id,
            version=next_version,
            allowed_lab_identifiers=payload.allowed_lab_identifiers,
            allowed_hostnames=payload.allowed_hostnames,
            allowed_path_prefixes=payload.allowed_path_prefixes,
            excluded_paths=payload.excluded_paths,
            max_requests_per_sec=payload.max_requests_per_sec,
            scan_intensity=payload.scan_intensity,
            expires_at=payload.expires_at,
            created_by=actor.id,
        )
        self.audit.record_event(
            event_type="scope_policy.created",
            resource_type="scope_policy",
            resource_id=str(policy.id),
            action="create",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "target_id": str(target_id),
                "version": policy.version,
                "allowed_lab_identifiers": policy.allowed_lab_identifiers,
                "allowed_hostname_count": len(policy.allowed_hostnames),
                "max_requests_per_sec": policy.max_requests_per_sec,
            },
            strict=True,
        )
        self.db.refresh(policy)
        return policy

    def update_draft(self, policy_id: UUID, payload: ScopePolicyUpdate, actor: User) -> ScopePolicy:
        """Update a policy only while it remains in draft + pending_review state."""
        policy = self.get_policy(policy_id)
        if (
            policy.policy_status != ScopePolicyStatus.DRAFT
            or policy.authorization_status != ScopeAuthorizationStatus.PENDING_REVIEW
        ):
            raise ConflictError(
                "Only draft policies pending review can be updated; create a new version instead."
            )

        updated_fields: list[str] = []
        for field_name in (
            "allowed_lab_identifiers",
            "allowed_hostnames",
            "allowed_path_prefixes",
            "excluded_paths",
            "max_requests_per_sec",
            "scan_intensity",
            "expires_at",
        ):
            new_val = getattr(payload, field_name)
            if new_val is not None:
                setattr(policy, field_name, new_val)
                updated_fields.append(field_name)

        self.policies.save(policy)
        self.audit.record_event(
            event_type="scope_policy.updated",
            resource_type="scope_policy",
            resource_id=str(policy.id),
            action="update",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "target_id": str(policy.target_id),
                "version": policy.version,
                "updated_fields": updated_fields,
            },
            strict=True,
        )
        self.db.refresh(policy)
        return policy

    def review_policy(
        self, policy_id: UUID, payload: ScopePolicyReviewRequest, admin: User
    ) -> ScopePolicy:
        """Admin-only review to approve (and optionally activate) or reject a draft."""
        policy = self.policies.get_by_id_for_update(
            policy_id, workspace_id=self.workspace_id
        )
        if policy is None:
            raise NotFoundError("Scope policy not found.")
        if payload.expected_updated_at is not None:
            expected = payload.expected_updated_at.astimezone(UTC)
            actual = policy.updated_at.astimezone(UTC)
            if expected != actual:
                self.audit.record_event(
                    event_type="scope_policy.review_stale",
                    resource_type="scope_policy",
                    resource_id=str(policy.id),
                    action="review",
                    outcome=AuditOutcome.DENIED,
                    actor=admin,
                    metadata={
                        "target_id": str(policy.target_id),
                        "version": policy.version,
                        "expected_updated_at": expected.isoformat(),
                        "actual_updated_at": actual.isoformat(),
                    },
                    strict=True,
                )
                raise ConflictError("Scope policy changed since it was loaded.")
        if policy.created_by == admin.id:
            self.audit.record_event(
                event_type="scope_policy.review_self_approval_denied",
                resource_type="scope_policy",
                resource_id=str(policy.id),
                action="review",
                outcome=AuditOutcome.DENIED,
                actor=admin,
                metadata={
                    "target_id": str(policy.target_id),
                    "version": policy.version,
                    "maker_id": str(policy.created_by),
                },
                strict=True,
            )
            raise AuthorizationError("Policy creators cannot review their own policies.")
        if (
            policy.authorization_status != ScopeAuthorizationStatus.PENDING_REVIEW
            or policy.policy_status != ScopePolicyStatus.DRAFT
        ):
            raise ConflictError("Only pending draft scope policies can be reviewed.")

        now = datetime.now(UTC)
        if policy.expires_at.astimezone(UTC) <= now:
            policy.authorization_status = ScopeAuthorizationStatus.EXPIRED
            policy.policy_status = ScopePolicyStatus.DISABLED
            self.policies.save(policy)
            self.audit.record_event(
                event_type="scope_policy.expired",
                resource_type="scope_policy",
                resource_id=str(policy.id),
                action="review",
                outcome=AuditOutcome.DENIED,
                actor=admin,
                metadata={"target_id": str(policy.target_id), "version": policy.version},
                strict=True,
            )
            raise ConflictError("Cannot approve an already-expired scope policy.")

        policy.reviewed_by = admin.id
        policy.reviewed_at = now
        policy.review_note = payload.review_note

        if payload.decision == "reject":
            policy.authorization_status = ScopeAuthorizationStatus.REVOKED
            policy.policy_status = ScopePolicyStatus.DISABLED
            self.policies.save(policy)
            self.audit.record_event(
                event_type="scope_policy.rejected",
                resource_type="scope_policy",
                resource_id=str(policy.id),
                action="reject",
                outcome=AuditOutcome.SUCCESS,
                actor=admin,
                metadata={"target_id": str(policy.target_id), "version": policy.version},
                strict=True,
            )
            self.db.refresh(policy)
            return policy

        policy.authorization_status = ScopeAuthorizationStatus.APPROVED
        if payload.activate:
            self.policies.disable_active_for_target(
                policy.target_id, workspace_id=self.workspace_id
            )
            policy.policy_status = ScopePolicyStatus.ACTIVE

        self.policies.save(policy)
        self.audit.record_event(
            event_type="scope_policy.approved",
            resource_type="scope_policy",
            resource_id=str(policy.id),
            action="approve",
            outcome=AuditOutcome.SUCCESS,
            actor=admin,
            metadata={
                "target_id": str(policy.target_id),
                "version": policy.version,
                "activated": payload.activate,
            },
            strict=True,
        )
        self.db.refresh(policy)
        return policy

    def revoke_policy(self, policy_id: UUID, reason: str, actor: User) -> ScopePolicy:
        """Immediately revoke authorization and disable the scope policy."""
        policy = self.policies.get_by_id_for_update(
            policy_id, workspace_id=self.workspace_id
        )
        if policy is None:
            raise NotFoundError("Scope policy not found.")
        if policy.authorization_status == ScopeAuthorizationStatus.REVOKED:
            raise ConflictError("Scope policy is already revoked.")

        policy.authorization_status = ScopeAuthorizationStatus.REVOKED
        policy.policy_status = ScopePolicyStatus.DISABLED
        policy.revoked_by = actor.id
        policy.revoked_at = datetime.now(UTC)
        policy.revocation_reason = reason

        self.policies.save(policy)
        self.audit.record_event(
            event_type="scope_policy.revoked",
            resource_type="scope_policy",
            resource_id=str(policy.id),
            action="revoke",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "target_id": str(policy.target_id),
                "version": policy.version,
                "reason": reason,
            },
            strict=True,
        )
        self.db.refresh(policy)
        return policy

    def disable_policy(
        self, policy_id: UUID, actor: User, reason: str | None = None
    ) -> ScopePolicy:
        """Disable an active scope policy without revoking its historical approval."""
        policy = self.policies.get_by_id_for_update(
            policy_id, workspace_id=self.workspace_id
        )
        if policy is None:
            raise NotFoundError("Scope policy not found.")
        if policy.policy_status != ScopePolicyStatus.ACTIVE:
            raise ConflictError("Only active scope policies can be disabled.")

        policy.policy_status = ScopePolicyStatus.DISABLED
        self.policies.save(policy)
        self.audit.record_event(
            event_type="scope_policy.disabled",
            resource_type="scope_policy",
            resource_id=str(policy.id),
            action="disable",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "target_id": str(policy.target_id),
                "version": policy.version,
                "reason": reason,
            }
            if reason
            else {"target_id": str(policy.target_id), "version": policy.version},
            strict=True,
        )
        self.db.refresh(policy)
        return policy
