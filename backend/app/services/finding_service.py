"""Business logic for synthetic Finding management, status transitions, and risk acceptance."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.exceptions import AppError, AuthorizationError, ConflictError, NotFoundError
from app.models.assessment import AssessmentStatus
from app.models.audit_log import AuditOutcome
from app.models.finding import Finding, FindingSeverity, FindingStatus
from app.models.user import User, UserRole
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.finding_repository import FindingRepository
from app.schemas.finding import (
    FindingCreate,
    FindingDetailRead,
    FindingRead,
    FindingStatusUpdate,
    FindingUpdate,
    PaginatedFindingsResponse,
    RiskSummaryRead,
)
from app.services.audit_service import AuditService

_ALLOWED_STATUS_TRANSITIONS: dict[FindingStatus, set[FindingStatus]] = {
    FindingStatus.OPEN: {FindingStatus.TRIAGED},
    FindingStatus.TRIAGED: {
        FindingStatus.REMEDIATED,
        FindingStatus.FALSE_POSITIVE,
        FindingStatus.ACCEPTED_RISK,
    },
    FindingStatus.REMEDIATED: {FindingStatus.OPEN},
    FindingStatus.FALSE_POSITIVE: {FindingStatus.OPEN},
    FindingStatus.ACCEPTED_RISK: set(),
}


class FindingService:
    """Manages synthetic findings, risk classification, and admin-only risk acceptance."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.assessments = AssessmentRepository(db)
        self.findings = FindingRepository(db)
        self.audit = audit_service or AuditService(db)

    def _ensure_assessment_mutable(self, status: AssessmentStatus) -> None:
        if status in (AssessmentStatus.COMPLETED, AssessmentStatus.CANCELLED):
            raise ConflictError(f"Cannot create or modify findings on a {status.value} assessment.")

    def get_finding(self, finding_id: UUID) -> Finding:
        """Fetch a finding or raise NotFoundError."""
        finding = self.findings.get_by_id(
            finding_id,
            workspace_id=self.workspace_id,
        )
        if finding is None:
            raise NotFoundError("Finding not found.")
        return finding

    def get_finding_detail(self, finding_id: UUID) -> FindingDetailRead:
        """Return finding detail with synthetic evidence metadata items."""
        finding = self.get_finding(finding_id)
        return FindingDetailRead.model_validate(finding)

    def list_findings(
        self,
        *,
        assessment_id: UUID | None = None,
        target_id: UUID | None = None,
        severity: FindingSeverity | None = None,
        status: FindingStatus | None = None,
        category: str | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedFindingsResponse:
        """Return paginated synthetic findings matching optional filters."""
        items, total = self.findings.list_findings(
            workspace_id=self.workspace_id,
            assessment_id=assessment_id,
            target_id=target_id,
            severity=severity,
            status=status,
            category=category,
            search=search,
            limit=limit,
            offset=offset,
        )
        return PaginatedFindingsResponse(
            items=[FindingRead.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    def create_finding(self, assessment_id: UUID, payload: FindingCreate, actor: User) -> Finding:
        """Create a synthetic finding on a non-terminal assessment."""
        assessment = self.assessments.get_by_id(
            assessment_id,
            workspace_id=self.workspace_id,
        )
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        self._ensure_assessment_mutable(assessment.status)

        finding = self.findings.create(
            workspace_id=self.workspace_id,
            assessment_id=assessment.id,
            target_id=assessment.target_id,
            title=payload.title,
            category=payload.category,
            severity=payload.severity,
            risk_priority=payload.risk_priority,
            risk_score=payload.risk_score,
            affected_component=payload.affected_component,
            description=payload.description,
            remediation_guidance=payload.remediation_guidance,
            created_by=actor.id,
        )
        self.audit.record_event(
            event_type="finding.created",
            resource_type="finding",
            resource_id=str(finding.id),
            action="create",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "assessment_id": str(assessment.id),
                "target_id": str(assessment.target_id),
                "severity": finding.severity.value,
            },
            strict=True,
        )
        self.db.refresh(finding)
        return finding

    def update_finding(self, finding_id: UUID, payload: FindingUpdate, actor: User) -> Finding:
        """Update finding metadata (severity overrides are restricted to admin)."""
        finding = self.get_finding(finding_id)
        self._ensure_assessment_mutable(finding.assessment.status)

        severity_changed = payload.severity is not None and payload.severity != finding.severity
        if severity_changed and actor.role != UserRole.ADMIN:
            self.audit.record_event(
                event_type="finding.severity_change_denied",
                resource_type="finding",
                resource_id=str(finding.id),
                action="update_severity",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={
                    "current_severity": finding.severity.value,
                    "requested_severity": payload.severity.value if payload.severity else None,
                },
                strict=True,
            )
            raise AuthorizationError("Only administrators can override finding severity.")
        if severity_changed and finding.created_by == actor.id:
            self.audit.record_event(
                event_type="finding.severity_change_self_approval_denied",
                resource_type="finding",
                resource_id=str(finding.id),
                action="update_severity",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"finding_created_by": str(finding.created_by)},
                strict=True,
            )
            raise AuthorizationError("Finding creators cannot approve their own severity changes.")

        previous_severity = finding.severity.value
        updates = payload.model_dump(exclude_unset=True)
        updated_fields = list(updates)
        for field_name, new_value in updates.items():
            setattr(finding, field_name, new_value)

        finding.updated_by = actor.id
        self.findings.save(finding)

        if severity_changed:
            self.audit.record_event(
                event_type="finding.severity_changed",
                resource_type="finding",
                resource_id=str(finding.id),
                action="update_severity",
                outcome=AuditOutcome.SUCCESS,
                actor=actor,
                metadata={
                    "previous_severity": previous_severity,
                    "new_severity": finding.severity.value,
                    "updated_fields": updated_fields,
                },
                strict=True,
            )
        else:
            self.audit.record_event(
                event_type="finding.updated",
                resource_type="finding",
                resource_id=str(finding.id),
                action="update",
                outcome=AuditOutcome.SUCCESS,
                actor=actor,
                metadata={"updated_fields": updated_fields},
                strict=True,
            )

        self.db.refresh(finding)
        return finding

    def update_status(self, finding_id: UUID, payload: FindingStatusUpdate, actor: User) -> Finding:
        """Transition finding status with admin-only risk acceptance enforcement."""
        finding = self.get_finding(finding_id)
        target_status = payload.status
        if target_status == FindingStatus.ACCEPTED_RISK and actor.role != UserRole.ADMIN:
            self.audit.record_event(
                event_type="finding.risk_accept_denied",
                resource_type="finding",
                resource_id=str(finding.id),
                action="accept_risk",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"actual_role": actor.role.value},
                strict=True,
            )
            raise AuthorizationError("Only administrators can accept finding risk.")
        if target_status == FindingStatus.ACCEPTED_RISK and finding.created_by == actor.id:
            self.audit.record_event(
                event_type="finding.risk_accept_self_approval_denied",
                resource_type="finding",
                resource_id=str(finding.id),
                action="accept_risk",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"finding_created_by": str(finding.created_by)},
                strict=True,
            )
            raise AuthorizationError("Finding creators cannot accept their own risk.")

        if actor.role == UserRole.VIEWER:
            self.audit.record_event(
                event_type="finding.status_change_denied",
                resource_type="finding",
                resource_id=str(finding.id),
                action="change_status",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"current_status": finding.status.value},
                strict=True,
            )
            raise AuthorizationError("Viewers cannot change finding status.")

        try:
            self._ensure_assessment_mutable(finding.assessment.status)
        except ConflictError:
            if target_status == FindingStatus.ACCEPTED_RISK:
                self._audit_risk_acceptance_denied(finding, actor, reason="assessment_terminal")
            raise

        allowed_next = _ALLOWED_STATUS_TRANSITIONS.get(finding.status, set())
        if target_status not in allowed_next:
            if target_status == FindingStatus.ACCEPTED_RISK:
                self._audit_risk_acceptance_denied(finding, actor, reason="invalid_transition")
            raise ConflictError(
                f"Invalid finding status transition: "
                f"{finding.status.value} -> {target_status.value}."
            )

        if target_status == FindingStatus.ACCEPTED_RISK:
            if not payload.risk_rationale or len(payload.risk_rationale) < 10:
                self._audit_risk_acceptance_denied(finding, actor, reason="rationale_required")
                raise AppError(
                    "A meaningful risk_rationale (at least 10 characters) is required "
                    "for risk acceptance.",
                    code="risk_rationale_required",
                    status_code=422,
                )

            previous = finding.status.value
            finding.status = FindingStatus.ACCEPTED_RISK
            finding.risk_rationale = payload.risk_rationale
            finding.reviewed_by = actor.id
            finding.reviewed_at = datetime.now(UTC)
            finding.updated_by = actor.id
            self.findings.save(finding)
            self.audit.record_event(
                event_type="finding.risk_accepted",
                resource_type="finding",
                resource_id=str(finding.id),
                action="accept_risk",
                outcome=AuditOutcome.SUCCESS,
                actor=actor,
                metadata={
                    "previous_status": previous,
                    "rationale_length": len(payload.risk_rationale),
                },
                strict=True,
            )
            self.db.refresh(finding)
            return finding

        previous = finding.status.value
        finding.status = target_status
        finding.updated_by = actor.id
        self.findings.save(finding)
        self.audit.record_event(
            event_type="finding.status_changed",
            resource_type="finding",
            resource_id=str(finding.id),
            action="change_status",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"previous_status": previous, "new_status": target_status.value},
            strict=True,
        )
        self.db.refresh(finding)
        return finding

    def _audit_risk_acceptance_denied(self, finding: Finding, actor: User, *, reason: str) -> None:
        """Persist a sanitized, strict audit record for a denied acceptance attempt."""
        self.audit.record_event(
            event_type="finding.risk_accept_denied",
            resource_type="finding",
            resource_id=str(finding.id),
            action="accept_risk",
            outcome=AuditOutcome.DENIED,
            actor=actor,
            metadata={"reason": reason, "current_status": finding.status.value},
            strict=True,
        )

    def get_risk_summary(
        self, *, target_id: UUID | None = None, assessment_id: UUID | None = None
    ) -> RiskSummaryRead:
        """Return database-aggregated synthetic risk summary."""
        (
            total_findings,
            total_evidence,
            accepted_risk_count,
            by_severity,
            by_status,
            by_priority,
        ) = self.findings.get_risk_summary(target_id=target_id, assessment_id=assessment_id)
        return RiskSummaryRead(
            target_id=target_id,
            assessment_id=assessment_id,
            total_findings=total_findings,
            total_evidence=total_evidence,
            accepted_risk_count=accepted_risk_count,
            by_severity=by_severity,
            by_status=by_status,
            by_priority=by_priority,
        )
