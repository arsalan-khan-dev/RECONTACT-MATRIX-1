"""Scope policy ORM model for deny-by-default authorization boundaries."""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.target import Target
    from app.models.user import User


class ScanIntensity(StrEnum):
    """Conservative throttling profile stored on a scope policy."""

    CONSERVATIVE = "conservative"
    STANDARD = "standard"


class ScopeAuthorizationStatus(StrEnum):
    """Governance approval state for a scope policy."""

    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REVOKED = "revoked"
    EXPIRED = "expired"


class ScopePolicyStatus(StrEnum):
    """Operational enablement state for a scope policy."""

    DRAFT = "draft"
    ACTIVE = "active"
    DISABLED = "disabled"


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]


class ScopePolicy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Versioned, deny-by-default scope policy bound to a registered target."""

    __tablename__ = "scope_policies"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint("target_id", "version", name="uq_scope_policies_target_version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "jsonb_typeof(allowed_hostnames) = 'array'",
            name="allowed_hostnames_array",
        ),
        CheckConstraint(
            "max_requests_per_sec >= 1 AND max_requests_per_sec <= 20",
            name="max_rps_bounds",
        ),
        Index(
            "uq_scope_policies_one_active_per_target",
            "target_id",
            unique=True,
            postgresql_where=text("policy_status = 'active'"),
        ),
    )

    target_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("targets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    allowed_lab_identifiers: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    allowed_hostnames: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    allowed_path_prefixes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=lambda: ["/"]
    )
    excluded_paths: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    max_requests_per_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    scan_intensity: Mapped[ScanIntensity] = mapped_column(
        Enum(ScanIntensity, name="scan_intensity", values_callable=_enum_values),
        nullable=False,
        default=ScanIntensity.CONSERVATIVE,
    )
    authorization_status: Mapped[ScopeAuthorizationStatus] = mapped_column(
        Enum(
            ScopeAuthorizationStatus,
            name="scope_authorization_status",
            values_callable=_enum_values,
        ),
        nullable=False,
        default=ScopeAuthorizationStatus.PENDING_REVIEW,
        index=True,
    )
    policy_status: Mapped[ScopePolicyStatus] = mapped_column(
        Enum(
            ScopePolicyStatus,
            name="scope_policy_status",
            values_callable=_enum_values,
        ),
        nullable=False,
        default=ScopePolicyStatus.DRAFT,
        index=True,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )

    created_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewed_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    revoked_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    target: Mapped["Target"] = relationship("Target", back_populates="scope_policies")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    reviewer: Mapped["User | None"] = relationship("User", foreign_keys=[reviewed_by])
    revoker: Mapped["User | None"] = relationship("User", foreign_keys=[revoked_by])
