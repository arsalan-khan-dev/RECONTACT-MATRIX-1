"""Workspace and membership persistence."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.models.workspace import (
    Workspace,
    WorkspaceMembership,
    WorkspaceMembershipStatus,
    WorkspaceStatus,
)


class WorkspaceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_user(self, user_id: UUID) -> list[Workspace]:
        stmt = (
            select(Workspace)
            .join(
                WorkspaceMembership,
                WorkspaceMembership.workspace_id == Workspace.id,
            )
            .where(
                WorkspaceMembership.user_id == user_id,
                WorkspaceMembership.status == WorkspaceMembershipStatus.ACTIVE,
                WorkspaceMembership.is_active.is_(True),
                Workspace.status == WorkspaceStatus.ACTIVE,
            )
            .order_by(Workspace.name)
        )
        return list(self.db.scalars(stmt).all())

    def get_by_id(self, workspace_id: UUID) -> Workspace | None:
        return self.db.get(Workspace, workspace_id)

    def get_membership(
        self,
        *,
        workspace_id: UUID,
        user_id: UUID,
    ) -> WorkspaceMembership | None:
        stmt = select(WorkspaceMembership).where(
            WorkspaceMembership.workspace_id == workspace_id,
            WorkspaceMembership.user_id == user_id,
            WorkspaceMembership.status == WorkspaceMembershipStatus.ACTIVE,
            WorkspaceMembership.is_active.is_(True),
        )
        return self.db.scalar(stmt)

    def create_workspace(
        self,
        *,
        name: str,
        slug: str,
        created_by: UUID,
    ) -> Workspace:
        workspace = Workspace(name=name, slug=slug, created_by=created_by)
        self.db.add(workspace)
        self.db.flush()
        membership = WorkspaceMembership(
            workspace_id=workspace.id,
            user_id=created_by,
            role=UserRole.ADMIN,
            status=WorkspaceMembershipStatus.ACTIVE,
            is_active=True,
        )
        self.db.add(membership)
        self.db.flush()
        return workspace

    def set_membership(
        self,
        *,
        workspace_id: UUID,
        user_id: UUID,
        role: UserRole,
    ) -> WorkspaceMembership:
        membership = self.get_membership(workspace_id=workspace_id, user_id=user_id)
        if membership is None:
            stmt = select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
            )
            membership = self.db.scalar(stmt)
        if membership is None:
            membership = WorkspaceMembership(
                workspace_id=workspace_id,
                user_id=user_id,
            )
            self.db.add(membership)
        membership.role = role
        membership.status = WorkspaceMembershipStatus.ACTIVE
        membership.is_active = True
        membership.removed_at = None
        membership.removed_by = None
        self.db.flush()
        return membership

    def remove_membership(
        self,
        *,
        membership: WorkspaceMembership,
        removed_by: UUID,
    ) -> None:
        membership.status = WorkspaceMembershipStatus.REMOVED
        membership.is_active = False
        membership.removed_at = datetime.now(UTC)
        membership.removed_by = removed_by
        user = self.db.get(User, membership.user_id)
        if user is not None:
            user.auth_version += 1
        self.db.flush()
