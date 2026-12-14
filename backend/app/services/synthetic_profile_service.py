"""Apply built-in synthetic fixture profiles to assessment records only."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.assessment import AssessmentStatus
from app.models.audit_log import AuditOutcome
from app.models.finding import FindingOrigin
from app.models.user import User
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.finding_repository import FindingRepository
from app.schemas.finding import FindingRead
from app.schemas.synthetic_profiles import (
    SyntheticProfileApplyRead,
    SyntheticProfileApplyRequest,
    SyntheticProfileCatalogRead,
)
from app.services.audit_service import AuditService
from app.services.synthetic_profile_catalog import get_profile, list_profiles


class SyntheticProfileService:
    """Create persisted synthetic findings from a static, non-operational catalog."""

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

    def list_profiles(self) -> SyntheticProfileCatalogRead:
        """Return the versioned static fixture catalog."""
        return list_profiles()

    def apply_profile(
        self,
        assessment_id: UUID,
        payload: SyntheticProfileApplyRequest,
        actor: User,
    ) -> SyntheticProfileApplyRead:
        """Attach catalog fixtures to an assessment, idempotently and with provenance."""
        assessment = self.assessments.get_by_id_for_update(
            assessment_id, workspace_id=self.workspace_id
        )
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        if assessment.status in (AssessmentStatus.COMPLETED, AssessmentStatus.CANCELLED):
            raise ConflictError(
                f"Cannot add synthetic fixtures to a {assessment.status.value} assessment."
            )

        profile = get_profile(payload.profile_id)
        if profile is None:
            raise NotFoundError("Synthetic assessment profile not found.")
        if assessment.assessment_type not in profile.compatible_assessment_types:
            allowed = ", ".join(item.value for item in profile.compatible_assessment_types)
            raise ConflictError(
                f"This profile is compatible with assessment types: {allowed}.",
                code="profile_assessment_type_mismatch",
            )

        fixture_by_id = {fixture.fixture_id: fixture for fixture in profile.fixtures}
        selected_ids = payload.fixture_ids or list(fixture_by_id)
        if any(fixture_id not in fixture_by_id for fixture_id in selected_ids):
            raise AppError(
                "One or more fixture IDs are not part of this profile.",
                code="invalid_fixture_selection",
                status_code=422,
            )
        selected_fixtures = [fixture_by_id[fixture_id] for fixture_id in selected_ids]
        selected_id_list = [fixture.fixture_id for fixture in selected_fixtures]
        existing = {
            finding.source_fixture_id: finding
            for finding in self.findings.list_profile_fixtures(
                assessment.id,
                profile.profile_id,
                selected_id_list,
                workspace_id=self.workspace_id,
            )
        }

        created_count = 0
        for fixture in selected_fixtures:
            if fixture.fixture_id in existing:
                continue
            finding = self.findings.create(
                workspace_id=self.workspace_id,
                assessment_id=assessment.id,
                target_id=assessment.target_id,
                title=fixture.title,
                category=fixture.category,
                severity=fixture.severity,
                risk_priority=fixture.risk_priority,
                risk_score=fixture.risk_score,
                affected_component=fixture.affected_component,
                description=fixture.description,
                remediation_guidance=fixture.remediation_guidance,
                created_by=actor.id,
                origin=FindingOrigin.SYNTHETIC_FIXTURE,
                source_profile_id=profile.profile_id,
                source_fixture_id=fixture.fixture_id,
                source_fixture_version=profile.version,
            )
            existing[fixture.fixture_id] = finding
            created_count += 1

        findings = [existing[fixture_id] for fixture_id in selected_id_list]
        self.audit.record_event(
            event_type="assessment.synthetic_fixtures_applied",
            resource_type="assessment",
            resource_id=str(assessment.id),
            action="apply_synthetic_fixtures",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "profile_id": profile.profile_id,
                "profile_version": profile.version,
                "fixture_count": len(selected_fixtures),
                "created_count": created_count,
                "mode": "fixture_catalog_only",
            },
            strict=True,
        )
        return SyntheticProfileApplyRead(
            assessment_id=assessment.id,
            profile_id=profile.profile_id,
            profile_version=profile.version,
            fixture_count=len(selected_fixtures),
            created_count=created_count,
            findings=[FindingRead.model_validate(item) for item in findings],
        )
