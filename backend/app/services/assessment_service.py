"""Business logic for Assessment record-management, lifecycle, and scope pinning."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.models.assessment import Assessment, AssessmentStatus, AssessmentType
from app.models.assessment_run import AssessmentRun, AssessmentRunStatus
from app.models.audit_log import AuditOutcome
from app.models.scope_policy import (
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
)
from app.models.target import Target, TargetStatus
from app.models.user import User
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.scope_policy_repository import ScopePolicyRepository
from app.repositories.target_repository import TargetRepository
from app.schemas.assessment import (
    AssessmentCreate,
    AssessmentDetailRead,
    AssessmentRead,
    AssessmentReviewRequest,
    AssessmentSummaryRead,
    AssessmentUpdate,
    PaginatedAssessmentsResponse,
)
from app.schemas.scope_policy import ScopePolicySummary
from app.services.audit_service import AuditService
from app.services.phase5_snapshot_service import SnapshotService


class AssessmentService:
    """Manages assessment governance records without initiating any network or scan activity."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.assessments = AssessmentRepository(db)
        self.targets = TargetRepository(db)
        self.policies = ScopePolicyRepository(db)
        self.audit = audit_service or AuditService(db)

    def _validate_target_and_policy(
        self, target: Target | None, policy: ScopePolicy | None
    ) -> tuple[Target, ScopePolicy]:
        if target is None:
            raise NotFoundError("Target not found.")
        if target.status != TargetStatus.ACTIVE:
            raise ConflictError(
                "Target must be active to associate or advance an assessment "
                f"(status={target.status.value})."
            )
        if not target.authorization_confirmed:
            raise ConflictError("Target authorization confirmation is required.")

        if policy is None:
            raise ConflictError(
                "Target has no active approved scope policy to pin.",
                code="scope_policy_unavailable",
            )
        if policy.target_id != target.id:
            raise ConflictError("Pinned scope policy does not belong to the target.")
        if policy.authorization_status == ScopeAuthorizationStatus.REVOKED:
            raise ConflictError(
                "Pinned scope policy authorization has been revoked.",
                code="scope_policy_revoked",
            )
        if policy.expires_at.astimezone(UTC) <= datetime.now(UTC):
            raise ConflictError(
                "Pinned scope policy has expired.",
                code="scope_policy_expired",
            )
        if policy.authorization_status != ScopeAuthorizationStatus.APPROVED:
            raise ConflictError(
                "Pinned scope policy is not approved.",
                code="scope_policy_not_approved",
            )
        if policy.policy_status != ScopePolicyStatus.ACTIVE:
            raise ConflictError(
                "Pinned scope policy is not active. Create a new assessment against the "
                "currently active approved policy instead of silently rebinding this record.",
                code="scope_policy_disabled",
            )
        return target, policy

    def get_assessment(self, assessment_id: UUID) -> Assessment:
        """Fetch an assessment or raise NotFoundError."""
        assessment = self.assessments.get_by_id(
            assessment_id,
            workspace_id=self.workspace_id,
        )
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        return assessment

    def get_assessment_detail(self, assessment_id: UUID) -> AssessmentDetailRead:
        """Fetch assessment detail enriched with target name and pinned scope policy."""
        assessment = self.get_assessment(assessment_id)
        detail = AssessmentDetailRead.model_validate(
            {
                **{
                    col: getattr(assessment, col)
                    for col in (
                        "id",
                        "target_id",
                        "scope_policy_id",
                        "name",
                        "description",
                        "assessment_type",
                        "status",
                        "notes",
                        "approved_by",
                        "approved_at",
                        "started_at",
                        "completed_at",
                        "cancelled_at",
                        "cancellation_reason",
                        "created_by",
                        "updated_by",
                        "created_at",
                        "updated_at",
                        "submitted_by",
                        "submitted_at",
                        "reviewed_by",
                        "reviewed_at",
                        "review_note",
                    )
                },
                "target_name": assessment.target.name,
                "pinned_scope_policy": ScopePolicySummary.model_validate(assessment.scope_policy),
            }
        )
        return detail

    def list_assessments(
        self,
        *,
        target_id: UUID | None = None,
        status: AssessmentStatus | None = None,
        assessment_type: AssessmentType | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedAssessmentsResponse:
        """Return paginated assessments matching optional filters."""
        items, total = self.assessments.list_assessments(
            workspace_id=self.workspace_id,
            target_id=target_id,
            status=status,
            assessment_type=assessment_type,
            search=search,
            limit=limit,
            offset=offset,
        )
        return PaginatedAssessmentsResponse(
            items=[AssessmentRead.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    def create_draft(self, payload: AssessmentCreate, actor: User) -> Assessment:
        """Create a draft assessment pinned to the target's active approved scope policy."""
        target = self.targets.get_by_id(
            payload.target_id,
            workspace_id=self.workspace_id,
        )
        active_policy = (
            self.policies.get_active_for_target(
                target.id,
                workspace_id=self.workspace_id,
            )
            if target is not None
            else None
        )
        target, policy = self._validate_target_and_policy(target, active_policy)

        assessment = self.assessments.create(
            workspace_id=self.workspace_id,
            target_id=target.id,
            scope_policy_id=policy.id,
            name=payload.name,
            description=payload.description,
            assessment_type=payload.assessment_type,
            notes=payload.notes,
            created_by=actor.id,
        )
        self.audit.record_event(
            event_type="assessment.created",
            resource_type="assessment",
            resource_id=str(assessment.id),
            action="create",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "target_id": str(target.id),
                "scope_policy_id": str(policy.id),
                "scope_policy_version": policy.version,
                "assessment_type": assessment.assessment_type.value,
            },
            strict=True,
        )
        self.db.refresh(assessment)
        return assessment

    def update_draft(
        self, assessment_id: UUID, payload: AssessmentUpdate, actor: User
    ) -> Assessment:
        """Update assessment metadata only while in draft status."""
        assessment = self.get_assessment(assessment_id)
        if assessment.status != AssessmentStatus.DRAFT:
            raise ConflictError("Only draft assessments can be updated.")

        updated_fields: list[str] = []
        for field_name in ("name", "description", "assessment_type", "notes"):
            new_val = getattr(payload, field_name)
            if new_val is not None:
                setattr(assessment, field_name, new_val)
                updated_fields.append(field_name)

        assessment.updated_by = actor.id
        self.assessments.save(assessment)
        self.audit.record_event(
            event_type="assessment.updated",
            resource_type="assessment",
            resource_id=str(assessment.id),
            action="update",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"updated_fields": updated_fields},
            strict=True,
        )
        self.db.refresh(assessment)
        return assessment

    def submit_for_approval(self, assessment_id: UUID, actor: User) -> Assessment:
        """Transition draft -> pending_approval after revalidating pinned scope policy."""
        assessment = self.get_assessment(assessment_id)
        if assessment.status != AssessmentStatus.DRAFT:
            raise ConflictError("Only draft assessments can be submitted for approval.")

        try:
            self._validate_target_and_policy(assessment.target, assessment.scope_policy)
        except ConflictError as exc:
            self.audit.record_event(
                event_type="assessment.submit_denied",
                resource_type="assessment",
                resource_id=str(assessment.id),
                action="submit",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"reason": exc.message},
                strict=True,
            )
            raise

        assessment.status = AssessmentStatus.PENDING_APPROVAL
        assessment.submitted_by = actor.id
        assessment.submitted_at = datetime.now(UTC)
        assessment.updated_by = actor.id
        self.assessments.save(assessment)
        self.audit.record_event(
            event_type="assessment.submitted",
            resource_type="assessment",
            resource_id=str(assessment.id),
            action="submit",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "target_id": str(assessment.target_id),
                "pinned_scope_policy_id": str(assessment.scope_policy_id),
                "pinned_scope_version": assessment.scope_policy.version,
            },
            strict=True,
        )
        self.db.refresh(assessment)
        return assessment

    def review_assessment(
        self, assessment_id: UUID, payload: AssessmentReviewRequest, admin: User
    ) -> Assessment:
        """Admin-only review: approve or reject/return pending_approval assessment to draft."""
        assessment = self.assessments.get_by_id_for_update(
            assessment_id, workspace_id=self.workspace_id
        )
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        if payload.expected_updated_at is not None:
            expected = payload.expected_updated_at.astimezone(UTC)
            actual = assessment.updated_at.astimezone(UTC)
            if expected != actual:
                self.audit.record_event(
                    event_type="assessment.review_stale",
                    resource_type="assessment",
                    resource_id=str(assessment.id),
                    action="review",
                    outcome=AuditOutcome.DENIED,
                    actor=admin,
                    metadata={
                        "assessment_id": str(assessment.id),
                        "expected_updated_at": expected.isoformat(),
                        "actual_updated_at": actual.isoformat(),
                    },
                    strict=True,
                )
                raise ConflictError("Assessment changed since it was loaded.")
        if assessment.created_by == admin.id or assessment.submitted_by == admin.id:
            self.audit.record_event(
                event_type="assessment.review_self_approval_denied",
                resource_type="assessment",
                resource_id=str(assessment.id),
                action="review",
                outcome=AuditOutcome.DENIED,
                actor=admin,
                metadata={
                    "assessment_id": str(assessment.id),
                    "maker_id": str(assessment.created_by),
                    "submitted_by": str(assessment.submitted_by)
                    if assessment.submitted_by
                    else None,
                },
                strict=True,
            )
            raise AuthorizationError("Assessment creators and submitters cannot review it.")
        if assessment.status != AssessmentStatus.PENDING_APPROVAL:
            raise ConflictError("Only assessments pending approval can be reviewed.")

        if payload.decision == "reject":
            assessment.status = AssessmentStatus.DRAFT
            assessment.approved_by = None
            assessment.approved_at = None
            assessment.reviewed_by = admin.id
            assessment.reviewed_at = datetime.now(UTC)
            assessment.review_note = payload.review_note
            assessment.updated_by = admin.id
            self.assessments.save(assessment)
            self.audit.record_event(
                event_type="assessment.rejected",
                resource_type="assessment",
                resource_id=str(assessment.id),
                action="reject",
                outcome=AuditOutcome.SUCCESS,
                actor=admin,
                metadata={"review_note_length": len(payload.review_note)},
                strict=True,
            )
            self.db.refresh(assessment)
            return assessment

        try:
            self._validate_target_and_policy(assessment.target, assessment.scope_policy)
        except ConflictError as exc:
            self.audit.record_event(
                event_type="assessment.approve_denied",
                resource_type="assessment",
                resource_id=str(assessment.id),
                action="approve",
                outcome=AuditOutcome.DENIED,
                actor=admin,
                metadata={
                    "reason": exc.message,
                    "pinned_scope_policy_id": str(assessment.scope_policy_id),
                },
                strict=True,
            )
            raise

        now = datetime.now(UTC)
        assessment.status = AssessmentStatus.APPROVED
        assessment.approved_by = admin.id
        assessment.approved_at = now
        assessment.reviewed_by = admin.id
        assessment.reviewed_at = now
        assessment.review_note = payload.review_note
        assessment.updated_by = admin.id
        self.assessments.save(assessment)
        self.audit.record_event(
            event_type="assessment.approved",
            resource_type="assessment",
            resource_id=str(assessment.id),
            action="approve",
            outcome=AuditOutcome.SUCCESS,
            actor=admin,
            metadata={
                "pinned_scope_policy_id": str(assessment.scope_policy_id),
                "pinned_scope_version": assessment.scope_policy.version,
                "review_note_length": len(payload.review_note),
            },
            strict=True,
        )
        self.db.refresh(assessment)
        return assessment

    def start_assessment(self, assessment_id: UUID, actor: User) -> Assessment:
        """Transition approved -> in_progress (record-management state only, no scans)."""
        assessment = self.get_assessment(assessment_id)
        if assessment.status != AssessmentStatus.APPROVED:
            raise ConflictError("Only approved assessments can be started.")

        try:
            self._validate_target_and_policy(assessment.target, assessment.scope_policy)
        except ConflictError as exc:
            self.audit.record_event(
                event_type="assessment.start_denied",
                resource_type="assessment",
                resource_id=str(assessment.id),
                action="start",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={
                    "reason": exc.message,
                    "pinned_scope_policy_id": str(assessment.scope_policy_id),
                },
                strict=True,
            )
            raise

        assessment.status = AssessmentStatus.IN_PROGRESS
        assessment.started_at = datetime.now(UTC)
        assessment.updated_by = actor.id
        self.assessments.save(assessment)
        self.audit.record_event(
            event_type="assessment.started",
            resource_type="assessment",
            resource_id=str(assessment.id),
            action="start",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"mode": "record_management_only"},
            strict=True,
        )
        self.db.refresh(assessment)
        return assessment

    def _reject_active_runs(self, assessment_id: UUID) -> None:
        terminal_statuses = {
            AssessmentRunStatus.COMPLETED,
            AssessmentRunStatus.FAILED,
            AssessmentRunStatus.CANCELLED,
            AssessmentRunStatus.EXPIRED,
            AssessmentRunStatus.REJECTED,
        }
        active_count = self.db.scalar(
            select(func.count(AssessmentRun.id)).where(
                AssessmentRun.assessment_id == assessment_id,
                AssessmentRun.status.not_in(terminal_statuses),
            )
        ) or 0
        if active_count:
            raise ConflictError(
                "Assessment cannot be completed or cancelled while active assessment runs exist.",
                code="assessment_active_runs_exist",
            )

    def complete_assessment(self, assessment_id: UUID, actor: User) -> Assessment:
        """Transition in_progress -> completed (terminal read-only record)."""
        assessment = self.get_assessment(assessment_id)
        if assessment.status != AssessmentStatus.IN_PROGRESS:
            raise ConflictError("Only in-progress assessments can be completed.")
        self._reject_active_runs(assessment_id)

        assessment.status = AssessmentStatus.COMPLETED
        assessment.completed_at = datetime.now(UTC)
        assessment.updated_by = actor.id
        self.assessments.save(assessment)
        SnapshotService(self.db, self.audit).create_completed_snapshot(assessment, actor)
        self.audit.record_event(
            event_type="assessment.completed",
            resource_type="assessment",
            resource_id=str(assessment.id),
            action="complete",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            strict=True,
        )
        self.db.refresh(assessment)
        return assessment

    def cancel_assessment(
        self, assessment_id: UUID, actor: User, reason: str | None = None
    ) -> Assessment:
        """Cancel a non-terminal assessment (terminal read-only state)."""
        assessment = self.get_assessment(assessment_id)
        if assessment.status in (AssessmentStatus.COMPLETED, AssessmentStatus.CANCELLED):
            raise ConflictError(
                f"Cannot cancel an assessment that is already {assessment.status.value}."
            )
        self._reject_active_runs(assessment_id)

        previous_status = assessment.status.value
        assessment.status = AssessmentStatus.CANCELLED
        assessment.cancelled_at = datetime.now(UTC)
        assessment.cancellation_reason = reason
        assessment.updated_by = actor.id
        self.assessments.save(assessment)
        self.audit.record_event(
            event_type="assessment.cancelled",
            resource_type="assessment",
            resource_id=str(assessment.id),
            action="cancel",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"previous_status": previous_status, "reason": reason},
            strict=True,
        )
        self.db.refresh(assessment)
        return assessment

    def get_summary(self, assessment_id: UUID) -> AssessmentSummaryRead:
        """Return aggregated synthetic finding and evidence counts for an assessment."""
        assessment = self.get_assessment(assessment_id)
        total_findings, total_evidence, by_severity, by_status = (
            self.assessments.get_summary_counts(assessment.id)
        )
        return AssessmentSummaryRead(
            assessment_id=assessment.id,
            status=assessment.status,
            total_findings=total_findings,
            total_evidence=total_evidence,
            by_severity=by_severity,
            by_status=by_status,
        )
