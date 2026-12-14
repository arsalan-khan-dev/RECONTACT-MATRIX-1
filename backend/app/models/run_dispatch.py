"""Database-only outbox records for approved assessment run dispatch."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.assessment_run import AssessmentRun
    from app.models.user import User


class RunDispatchStatus(StrEnum):
    PENDING = "pending"
    RETRY_WAIT = "retry_wait"
    DELIVERED = "delivered"
    BLOCKED = "blocked"
    FAILED = "failed"


class RunDispatchAttemptStatus(StrEnum):
    PENDING = "pending"
    RETRY_SCHEDULED = "retry_scheduled"
    DELIVERED = "delivered"
    BLOCKED = "blocked"
    FAILED = "failed"


class RunDispatchRequestType(StrEnum):
    INITIAL = "initial"
    RETRY = "retry"


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]


class RunDispatchOutbox(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Durable, single-run queue envelope; it never executes the run."""

    __tablename__ = "run_dispatch_outbox"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint("run_id", name="uq_run_dispatch_outbox_run"),
        CheckConstraint(
            "attempt_count BETWEEN 1 AND 5",
            name="attempt_count_bounds",
        ),
        CheckConstraint("length(plan_hash) = 64", name="plan_hash_length"),
        CheckConstraint(
            "task_name IN ('worker.health', 'synthetic.run', 'controlled_local.run', "
            "'authorized_config.run')",
            name="task_name_allowlisted",
        ),
        Index(
            "ix_run_dispatch_outbox_status_available_at",
            "status",
            "available_at",
        ),
    )

    run_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessment_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    task_name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="worker.health",
    )
    plan_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        "payload_json",
        JSONB,
        nullable=False,
    )
    status: Mapped[RunDispatchStatus] = mapped_column(
        Enum(
            RunDispatchStatus,
            name="run_dispatch_status",
            values_callable=_enum_values,
        ),
        nullable=False,
        default=RunDispatchStatus.PENDING,
        index=True,
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    request_correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    requested_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    run: Mapped["AssessmentRun"] = relationship(
        "AssessmentRun",
        back_populates="dispatch_outbox",
    )
    requester: Mapped["User"] = relationship("User", foreign_keys=[requested_by])
    attempts: Mapped[list["RunDispatchAttempt"]] = relationship(
        "RunDispatchAttempt",
        back_populates="outbox",
        order_by="RunDispatchAttempt.attempt_number",
    )


class RunDispatchAttempt(UUIDPrimaryKeyMixin, Base):
    """Idempotent request/delivery history for one outbox envelope."""

    __tablename__ = "run_dispatch_attempts"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint(
            "outbox_id",
            "attempt_number",
            name="uq_run_dispatch_attempts_number",
        ),
        UniqueConstraint(
            "workspace_id",
            "idempotency_key",
            name="uq_run_dispatch_attempts_workspace_idempotency_key",
        ),
        CheckConstraint("attempt_number BETWEEN 1 AND 5", name="attempt_number_bounds"),
        CheckConstraint(
            "length(idempotency_key) BETWEEN 8 AND 128",
            name="idempotency_key_length",
        ),
        CheckConstraint("length(correlation_id) BETWEEN 8 AND 64", name="correlation_length"),
        CheckConstraint(
            "length(request_correlation_id) BETWEEN 8 AND 64",
            name="request_correlation_length",
        ),
        CheckConstraint(
            "(request_type = 'initial' AND attempt_number = 1 "
            "AND retry_of_attempt_id IS NULL) OR "
            "(request_type = 'retry' AND attempt_number > 1 "
            "AND retry_of_attempt_id IS NOT NULL)",
            name="retry_attempt_link",
        ),
    )

    outbox_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("run_dispatch_outbox.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    request_type: Mapped[RunDispatchRequestType] = mapped_column(
        Enum(
            RunDispatchRequestType,
            name="run_dispatch_request_type",
            values_callable=_enum_values,
        ),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[RunDispatchAttemptStatus] = mapped_column(
        Enum(
            RunDispatchAttemptStatus,
            name="run_dispatch_attempt_status",
            values_callable=_enum_values,
        ),
        nullable=False,
        default=RunDispatchAttemptStatus.PENDING,
        index=True,
    )
    requested_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    retry_of_attempt_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("run_dispatch_attempts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    outbox: Mapped["RunDispatchOutbox"] = relationship(
        "RunDispatchOutbox",
        back_populates="attempts",
    )
    requester: Mapped["User"] = relationship("User", foreign_keys=[requested_by])
