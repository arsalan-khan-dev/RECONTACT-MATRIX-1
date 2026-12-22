"""Repository for versioned ScopePolicy persistence and queries."""

from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.scope_policy import (
    ScanIntensity,
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
)


class ScopePolicyRepository:
    """Encapsulates PostgreSQL operations for ScopePolicy."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, policy_id: UUID, workspace_id: UUID | None = None) -> ScopePolicy | None:
        """Fetch a scope policy by primary key."""
        if workspace_id is None:
            return None
        stmt = select(ScopePolicy).where(
            ScopePolicy.id == policy_id,
            ScopePolicy.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def get_by_id_for_update(
        self,
        policy_id: UUID,
        workspace_id: UUID | None = None,
    ) -> ScopePolicy | None:
        if workspace_id is None:
            return None
        stmt = select(ScopePolicy).where(
            ScopePolicy.id == policy_id,
            ScopePolicy.workspace_id == workspace_id,
        ).with_for_update()
        return self.db.scalar(stmt)

    def list_for_target(
        self,
        target_id: UUID,
        *,
        workspace_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ScopePolicy]:
        """List scope policy versions for a target ordered newest version first."""
        if workspace_id is None:
            return []
        stmt = (
            select(ScopePolicy)
            .where(
                ScopePolicy.target_id == target_id,
                ScopePolicy.workspace_id == workspace_id,
            )
            .order_by(ScopePolicy.version.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all())

    def get_active_for_target(
        self,
        target_id: UUID,
        workspace_id: UUID | None = None,
    ) -> ScopePolicy | None:
        """Return the currently active scope policy for a target, if any."""
        filters = [
            ScopePolicy.target_id == target_id,
            ScopePolicy.policy_status == ScopePolicyStatus.ACTIVE,
        ]
        if workspace_id is None:
            return None
        filters.append(ScopePolicy.workspace_id == workspace_id)
        stmt = select(ScopePolicy).where(*filters)
        return self.db.scalar(stmt)

    def get_max_version_for_target(
        self, target_id: UUID, workspace_id: UUID | None = None
    ) -> int:
        """Return the highest version number for a target (0 if none)."""
        if workspace_id is None:
            return 0
        stmt = select(func.coalesce(func.max(ScopePolicy.version), 0)).where(
            ScopePolicy.target_id == target_id,
            ScopePolicy.workspace_id == workspace_id,
        )
        return int(self.db.scalar(stmt) or 0)

    def disable_active_for_target(
        self, target_id: UUID, workspace_id: UUID | None = None
    ) -> None:
        """Disable any active policy for a target before activating a new version."""
        if workspace_id is None:
            return
        stmt = (
            update(ScopePolicy)
            .where(
                ScopePolicy.target_id == target_id,
                ScopePolicy.workspace_id == workspace_id,
                ScopePolicy.policy_status == ScopePolicyStatus.ACTIVE,
            )
            .values(policy_status=ScopePolicyStatus.DISABLED)
        )
        self.db.execute(stmt)
        self.db.flush()

    def create(
        self,
        *,
        workspace_id: UUID,
        target_id: UUID,
        version: int,
        allowed_lab_identifiers: list[str],
        allowed_hostnames: list[str],
        allowed_path_prefixes: list[str],
        excluded_paths: list[str],
        max_requests_per_sec: int,
        scan_intensity: ScanIntensity,
        expires_at: object,
        created_by: UUID,
    ) -> ScopePolicy:
        """Create a new pending_review/draft ScopePolicy version."""
        policy = ScopePolicy(
            workspace_id=workspace_id,
            target_id=target_id,
            version=version,
            allowed_lab_identifiers=allowed_lab_identifiers,
            allowed_hostnames=allowed_hostnames,
            allowed_path_prefixes=allowed_path_prefixes,
            excluded_paths=excluded_paths,
            max_requests_per_sec=max_requests_per_sec,
            scan_intensity=scan_intensity,
            authorization_status=ScopeAuthorizationStatus.PENDING_REVIEW,
            policy_status=ScopePolicyStatus.DRAFT,
            expires_at=expires_at,
            created_by=created_by,
        )
        self.db.add(policy)
        self.db.flush()
        return policy

    def save(self, policy: ScopePolicy) -> ScopePolicy:
        """Flush updates on an existing ScopePolicy."""
        self.db.add(policy)
        self.db.flush()
        return policy
