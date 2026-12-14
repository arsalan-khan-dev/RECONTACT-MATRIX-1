"""Workspace API schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.sanitization import sanitize_string
from app.models.user import UserRole
from app.models.workspace import WorkspaceMembershipStatus, WorkspaceStatus


class WorkspaceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=80)

    @field_validator("name")
    @classmethod
    def sanitize_name(cls, value: str) -> str:
        return sanitize_string(value.strip(), max_length=120)

    @field_validator("slug")
    @classmethod
    def normalize_slug(cls, value: str) -> str:
        slug = sanitize_string(value.strip().lower(), max_length=80)
        import re

        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise ValueError("slug must contain lowercase letters, numbers, and hyphens")
        return slug


class WorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    status: WorkspaceStatus
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    membership_role: UserRole | None = None


class WorkspaceMembershipWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    role: UserRole


class WorkspaceMembershipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    user_id: UUID
    role: UserRole
    status: WorkspaceMembershipStatus
    is_active: bool
    created_at: datetime
    updated_at: datetime
