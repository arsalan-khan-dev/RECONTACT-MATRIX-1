"""Target registry ORM model for authorized isolated lab environments."""

from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, Enum, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.scope_policy import ScopePolicy
    from app.models.user import User


class TargetType(StrEnum):
    """Classification of the registered lab target surface."""

    WEB = "web"
    API = "api"
    HYBRID = "hybrid"


class TargetStatus(StrEnum):
    """Lifecycle status of a registered target."""

    DRAFT = "draft"
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]


class Target(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Registered isolated laboratory target (metadata only; no network permissions implied)."""

    __tablename__ = "targets"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_type: Mapped[TargetType] = mapped_column(
        Enum(TargetType, name="target_type", values_callable=_enum_values),
        nullable=False,
    )
    base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    lab_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    authorization_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    authorization_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[TargetStatus] = mapped_column(
        Enum(TargetStatus, name="target_status", values_callable=_enum_values),
        nullable=False,
        default=TargetStatus.DRAFT,
        index=True,
    )
    created_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    updated_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    scope_policies: Mapped[list["ScopePolicy"]] = relationship(
        "ScopePolicy",
        back_populates="target",
        passive_deletes=True,
    )
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    updater: Mapped["User | None"] = relationship("User", foreign_keys=[updated_by])


Index(
    "uq_targets_workspace_name_lower",
    Target.workspace_id,
    func.lower(Target.name),
    unique=True,
)
