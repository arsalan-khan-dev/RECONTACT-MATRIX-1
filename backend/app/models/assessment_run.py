"""Assessment run governance records and append-only run history."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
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
    from app.models.assessment import Assessment
    from app.models.run_dispatch import RunDispatchOutbox
    from app.models.scope_policy import ScopePolicy
    from app.models.security_intelligence import AssessmentAuthorization
    from app.models.user import User


class AssessmentRunStatus(StrEnum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    QUEUED = "queued"
    DISPATCHING = "dispatching"
    RUNNING = "running"
    PAUSE_REQUESTED = "pause_requested"
    PAUSED = "paused"
    RESUME_REQUESTED = "resume_requested"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    FAILED = "failed"
    EXPIRED = "expired"
    REJECTED = "rejected"


class RunApprovalDecision(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVOKED = "revoked"


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]


class AssessmentRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A separate, exact-plan governance lifecycle for an assessment run."""

    __tablename__ = "assessment_runs"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint("assessment_id", "run_number", name="uq_assessment_runs_number"),
        UniqueConstraint(
            "workspace_id",
            "idempotency_key",
            name="uq_assessment_runs_workspace_idempotency_key",
        ),
        CheckConstraint("run_number >= 1", name="assessment_run_number_positive"),
        CheckConstraint("revision >= 1", name="assessment_run_revision_positive"),
        CheckConstraint("current_attempt >= 0", name="assessment_run_attempt_nonnegative"),
        CheckConstraint("length(plan_hash) = 64", name="assessment_run_plan_hash_length"),
        CheckConstraint(
            "length(idempotency_key) BETWEEN 8 AND 128",
            name="assessment_run_idempotency_key_length",
        ),
        CheckConstraint(
            "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
            "'authorized_config', 'authorized_live')",
            name="assessment_run_execution_mode_allowed",
        ),
        CheckConstraint(
            "(execution_mode IN ('authorized_config', 'authorized_live') "
            "AND target_hostname IS NOT NULL "
            "AND length(target_hostname) BETWEEN 1 AND 253) OR "
            "(execution_mode NOT IN ('authorized_config', 'authorized_live') "
            "AND target_hostname IS NULL)",
            name="assessment_run_target_hostname_mode",
        ),
        CheckConstraint(
            "execution_mode != 'controlled_local' OR local_fixture_id IS NOT NULL",
            name="assessment_run_local_fixture_required",
        ),
    )

    assessment_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    run_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[AssessmentRunStatus] = mapped_column(
        Enum(
            AssessmentRunStatus,
            name="assessment_run_status",
            values_callable=_enum_values,
        ),
        nullable=False,
        default=AssessmentRunStatus.DRAFT,
        index=True,
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    submitted_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    approved_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    scope_policy_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("scope_policies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    scope_policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    authorization_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessment_authorizations.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    target_hostname: Mapped[str | None] = mapped_column(String(253), nullable=True)
    execution_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="synthetic", server_default="synthetic"
    )
    adapter_id: Mapped[str] = mapped_column(
        String(80), nullable=False, default="synthetic.fixture.v1",
        server_default="synthetic.fixture.v1",
    )
    local_fixture_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    selected_modules: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_version: Mapped[str] = mapped_column(String(32), nullable=False)
    synthetic_fixture_id: Mapped[str] = mapped_column(String(128), nullable=False)
    plan_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)

    current_attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelling_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result_summary: Mapped[dict[str, Any] | None] = mapped_column(
        "result_summary_json",
        JSONB,
        nullable=True,
    )

    assessment: Mapped["Assessment"] = relationship("Assessment", foreign_keys=[assessment_id])
    scope_policy: Mapped["ScopePolicy"] = relationship(
        "ScopePolicy", foreign_keys=[scope_policy_id]
    )
    authorization: Mapped["AssessmentAuthorization | None"] = relationship(
        "AssessmentAuthorization", foreign_keys=[authorization_id]
    )
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    submitter: Mapped["User"] = relationship("User", foreign_keys=[submitted_by])
    approver: Mapped["User | None"] = relationship("User", foreign_keys=[approved_by])
    events: Mapped[list["RunEvent"]] = relationship(
        "RunEvent",
        back_populates="run",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    approvals: Mapped[list["RunApproval"]] = relationship(
        "RunApproval",
        back_populates="run",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    dispatch_outbox: Mapped["RunDispatchOutbox | None"] = relationship(
        "RunDispatchOutbox",
        back_populates="run",
        uselist=False,
    )


class RunApproval(UUIDPrimaryKeyMixin, Base):
    """Immutable run-plan approval or rejection decision history."""

    __tablename__ = "run_approvals"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint("run_id", "decision_number", name="uq_run_approvals_decision_number"),
        CheckConstraint("decision_number >= 1", name="run_approval_decision_number_positive"),
        CheckConstraint("length(plan_hash) = 64", name="run_approval_plan_hash_length"),
        CheckConstraint(
            "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
            "'authorized_config', 'authorized_live')",
            name="run_approval_execution_mode_allowed",
        ),
    )

    run_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessment_runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    decision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    decision: Mapped[RunApprovalDecision] = mapped_column(
        Enum(
            RunApprovalDecision,
            name="run_approval_decision",
            values_callable=_enum_values,
        ),
        nullable=False,
        index=True,
    )
    submitted_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    plan_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    scope_policy_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("scope_policies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    scope_policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    authorization_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessment_authorizations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    target_hostname: Mapped[str | None] = mapped_column(String(253), nullable=True)
    execution_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="synthetic", server_default="synthetic"
    )
    adapter_id: Mapped[str] = mapped_column(
        String(80), nullable=False, default="synthetic.fixture.v1",
        server_default="synthetic.fixture.v1",
    )
    profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_version: Mapped[str] = mapped_column(String(32), nullable=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    run: Mapped["AssessmentRun"] = relationship("AssessmentRun", back_populates="approvals")
    submitter: Mapped["User"] = relationship("User", foreign_keys=[submitted_by])
    reviewer: Mapped["User | None"] = relationship("User", foreign_keys=[reviewer_id])


class RunEvent(UUIDPrimaryKeyMixin, Base):
    """Append-only ordered lifecycle and control event history."""

    __tablename__ = "run_events"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint("run_id", "sequence_no", name="uq_run_events_sequence"),
        CheckConstraint("sequence_no >= 1", name="run_event_sequence_positive"),
    )

    run_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessment_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    previous_status: Mapped[AssessmentRunStatus | None] = mapped_column(
        Enum(
            AssessmentRunStatus,
            name="assessment_run_status",
            values_callable=_enum_values,
            create_type=False,
        ),
        nullable=True,
    )
    new_status: Mapped[AssessmentRunStatus] = mapped_column(
        Enum(
            AssessmentRunStatus,
            name="assessment_run_status",
            values_callable=_enum_values,
            create_type=False,
        ),
        nullable=False,
    )
    actor_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(
        "payload_json",
        JSONB,
        nullable=False,
        default=dict,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    run: Mapped["AssessmentRun"] = relationship("AssessmentRun", back_populates="events")


