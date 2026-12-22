"""Phase 4 provenance, score, local advisory, and record-only review workflows."""

import hashlib
import json
import unicodedata
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.sanitization import sanitize_string
from app.models.assessment import Assessment, AssessmentStatus
from app.models.audit_log import AuditOutcome
from app.models.finding import Finding, FindingOrigin, FindingSeverity, RiskPriority
from app.models.finding_evidence import FindingEvidence
from app.models.security_intelligence import (
    AssessmentAuthorization,
    AuthorizationStatus,
    FindingConfidence,
    FindingImportBatch,
    FindingImportOrigin,
    FindingIntelligenceRun,
    FindingReviewItem,
    FindingScoreAssessment,
    FindingSource,
    IntelligenceRunStatus,
    OwnershipVerificationStatus,
    ReviewItemStatus,
)
from app.models.user import User, UserRole
from app.schemas.security_intelligence import (
    AuthorizationCreate,
    AuthorizationReview,
    AuthorizationRevoke,
    FindingImportCreate,
    FindingImportRecord,
    FindingScoreCreate,
    ReviewItemCreate,
    ReviewItemDecision,
)
from app.services.audit_service import AuditService
from app.services.cvss31 import calculate_cvss31_base_score
from app.services.evidence_service import compute_canonical_integrity_hash
from app.services.gemini_service import GeminiService, GeminiServiceError

MANUAL_CALCULATOR_VERSION = "cvss31-v1"
AUTOMATED_CALCULATOR_VERSION = "automated-cvss31-v1"

_DEFAULT_PASSIVE_CVSS31_VECTORS: dict[FindingSeverity, str] = {
    FindingSeverity.INFO: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N",
    FindingSeverity.LOW: "CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:L/I:N/A:N",
    FindingSeverity.MEDIUM: "CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:U/C:L/I:N/A:N",
    FindingSeverity.HIGH: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N",
    FindingSeverity.CRITICAL: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
}


def default_cvss31_vector_for_severity(severity: FindingSeverity | str) -> str:
    """Return a deterministic, valid CVSS v3.1 base vector for a finding severity."""
    resolved = (
        severity if isinstance(severity, FindingSeverity) else FindingSeverity(severity.lower())
    )
    return _DEFAULT_PASSIVE_CVSS31_VECTORS[resolved]


def _risk_priority_from_cvss_score(score: float) -> RiskPriority:
    if score >= 9.0:
        return RiskPriority.P1
    if score >= 7.0:
        return RiskPriority.P2
    if score >= 4.0:
        return RiskPriority.P3
    return RiskPriority.P4


class AdvisoryProvider(Protocol):
    """Pure advisory interface. Implementations receive no network or mutation handles."""

    name: str

    def analyze(self, *, category: str, severity: str, remediation: str) -> dict[str, object]:
        """Return a structured advisory without modifying application records."""


class LocalAdvisoryProvider:
    """Deterministic local provider used without external data transfer."""

    name = "local-rule-based-advisory-v1"

    def analyze(self, *, category: str, severity: str, remediation: str) -> dict[str, object]:
        return {
            "is_advisory": True,
            "summary": (
                f"Review the {severity} {category} finding and verify the supplied evidence "
                "through an authorized human review."
            ),
            "remediation_guidance": remediation,
            "limitations": "Deterministic local analysis; not an LLM or independent verification.",
        }


def _normalize_identity(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).strip().casefold().split())


def _fingerprint(record: FindingImportRecord) -> str:
    identity = {
        "category": _normalize_identity(record.category),
        "title": _normalize_identity(record.title),
        "affected_component": _normalize_identity(record.affected_component),
    }
    encoded = json.dumps({"version": 1, **identity}, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


class SecurityIntelligenceService:
    """Coordinates Phase 4 record-only operations using existing database/audit patterns."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        provider: AdvisoryProvider | None = None,
        local_advisory_enabled: bool = False,
        gemini_service: GeminiService | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.audit = audit_service or AuditService(db)
        self.provider = provider or (LocalAdvisoryProvider() if local_advisory_enabled else None)
        self.gemini = gemini_service

    def _audit(
        self,
        *,
        event_type: str,
        resource_type: str,
        resource_id: str,
        action: str,
        outcome: AuditOutcome,
        actor: User,
        metadata: dict[str, object],
    ) -> None:
        self.audit.record_event(
            event_type=event_type,
            resource_type=resource_type,
            resource_id=resource_id,
            action=action,
            outcome=outcome,
            actor=actor,
            metadata=metadata,
            strict=True,
        )

    def create_authorization(
        self, assessment_id: UUID, payload: AuthorizationCreate, actor: User
    ) -> AssessmentAuthorization:
        if actor.role != UserRole.ANALYST:
            self._audit(
                event_type="authorization_record.create_denied",
                resource_type="assessment",
                resource_id=str(assessment_id),
                action="create",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"reason": "analyst_role_required"},
            )
            raise AuthorizationError("Only analysts can create authorization records.")
        assessment = self.db.scalar(
            select(Assessment).where(
                Assessment.id == assessment_id,
                Assessment.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        now = datetime.now(UTC)
        if payload.valid_until <= now:
            raise ConflictError("Authorization validity must extend into the future.")
        item = AssessmentAuthorization(
            workspace_id=self.workspace_id,
            assessment_id=assessment_id,
            authorization_reference=payload.authorization_reference,
            evidence_reference=payload.evidence_reference,
            authorized_hostnames=payload.authorized_hostnames,
            evidence_metadata=payload.evidence_metadata.model_dump(exclude_none=True),
            authorized_party=payload.authorized_party,
            purpose=payload.purpose,
            valid_from=payload.valid_from,
            valid_until=payload.valid_until,
            status=AuthorizationStatus.PENDING,
            ownership_verification_status=OwnershipVerificationStatus.PENDING,
            created_by=actor.id,
        )
        self.db.add(item)
        self.db.flush()
        self._audit(
            event_type="authorization_record.created",
            resource_type="assessment_authorization",
            resource_id=str(item.id),
            action="create",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "assessment_id": str(assessment_id),
                "status": item.status.value,
                "ownership_verification_status": item.ownership_verification_status.value,
                "authorized_hostname_count": len(item.authorized_hostnames),
            },
        )
        self.db.refresh(item)
        return item

    def list_authorizations(self, assessment_id: UUID) -> list[AssessmentAuthorization]:
        assessment = (
            self.db.scalar(
                select(Assessment).where(
                    Assessment.id == assessment_id,
                    Assessment.workspace_id == self.workspace_id,
                )
            )
            if self.workspace_id is not None
            else None
        )
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        return list(
            self.db.scalars(
                select(AssessmentAuthorization)
                .where(AssessmentAuthorization.assessment_id == assessment_id)
                .order_by(AssessmentAuthorization.created_at.desc())
            ).all()
        )

    def review_authorization(
        self, authorization_id: UUID, payload: AuthorizationReview, actor: User
    ) -> AssessmentAuthorization:
        if actor.role != UserRole.ADMIN:
            self._audit(
                event_type="authorization_record.review_denied",
                resource_type="assessment_authorization",
                resource_id=str(authorization_id),
                action="review",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"reason": "admin_role_required"},
            )
            raise AuthorizationError("Only admins can review authorization records.")
        item = self.db.scalar(
            select(AssessmentAuthorization).where(
                AssessmentAuthorization.id == authorization_id,
                AssessmentAuthorization.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if item is None:
            raise NotFoundError("Authorization record not found.")
        legacy_pending_verification = (
            item.status == AuthorizationStatus.APPROVED
            and item.ownership_verification_status == OwnershipVerificationStatus.PENDING
        )
        if item.status != AuthorizationStatus.PENDING and not legacy_pending_verification:
            raise ConflictError(
                "Only pending records or legacy approvals awaiting ownership verification "
                "can be reviewed."
            )
        if item.created_by == actor.id:
            self._audit(
                event_type="authorization_record.self_review_denied",
                resource_type="assessment_authorization",
                resource_id=str(item.id),
                action="review",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"assessment_id": str(item.assessment_id)},
            )
            raise AuthorizationError("Submitters cannot review their own authorization records.")
        if (
            payload.decision == "approve"
            and payload.ownership_verification != OwnershipVerificationStatus.VERIFIED.value
        ):
            raise ConflictError("Authorization cannot be approved without verified ownership.")
        item.status = (
            AuthorizationStatus.APPROVED
            if payload.decision == "approve"
            else AuthorizationStatus.REJECTED
        )
        item.ownership_verification_status = OwnershipVerificationStatus(
            payload.ownership_verification
        )
        item.review_note = payload.review_note
        item.reviewed_by = actor.id
        item.reviewed_at = datetime.now(UTC)
        self.db.flush()
        self._audit(
            event_type="authorization_record.reviewed",
            resource_type="assessment_authorization",
            resource_id=str(item.id),
            action=payload.decision,
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "assessment_id": str(item.assessment_id),
                "status": item.status.value,
                "ownership_verification_status": item.ownership_verification_status.value,
            },
        )
        self.db.refresh(item)
        return item

    def revoke_authorization(
        self, authorization_id: UUID, payload: AuthorizationRevoke, actor: User
    ) -> AssessmentAuthorization:
        item = self.db.scalar(
            select(AssessmentAuthorization).where(
                AssessmentAuthorization.id == authorization_id,
                AssessmentAuthorization.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if item is None:
            raise NotFoundError("Authorization record not found.")
        if item.status not in (AuthorizationStatus.PENDING, AuthorizationStatus.APPROVED):
            raise ConflictError("Only pending or approved authorization records can be revoked.")
        item.status = AuthorizationStatus.REVOKED
        item.review_note = payload.reason
        item.reviewed_by = actor.id
        item.reviewed_at = datetime.now(UTC)
        self.db.flush()
        self._audit(
            event_type="authorization_record.revoked",
            resource_type="assessment_authorization",
            resource_id=str(item.id),
            action="revoke",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"assessment_id": str(item.assessment_id), "status": item.status.value},
        )
        self.db.refresh(item)
        return item

    def import_findings(self, payload: FindingImportCreate, actor: User) -> FindingImportBatch:
        assessment = self.db.scalar(
            select(Assessment).where(
                Assessment.id == payload.assessment_id,
                Assessment.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        if assessment.status in (AssessmentStatus.COMPLETED, AssessmentStatus.CANCELLED):
            self._audit(
                event_type="finding_import.denied",
                resource_type="assessment",
                resource_id=str(assessment.id),
                action="import",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"reason": "terminal_assessment"},
            )
            raise ConflictError("Cannot import findings into a terminal assessment.")

        authorization: AssessmentAuthorization | None = None
        if payload.origin == FindingImportOrigin.AUTHORIZED_IMPORT:
            authorization = self.db.scalar(
                select(AssessmentAuthorization).where(
                    AssessmentAuthorization.id == payload.authorization_id,
                    AssessmentAuthorization.workspace_id == self.workspace_id,
                )
            ) if self.workspace_id is not None else None
            now = datetime.now(UTC)
            if (
                authorization is None
                or authorization.assessment_id != assessment.id
                or authorization.status != AuthorizationStatus.APPROVED
                or authorization.ownership_verification_status
                != OwnershipVerificationStatus.VERIFIED
                or authorization.valid_from > now
                or authorization.valid_until <= now
            ):
                self._audit(
                    event_type="finding_import.denied",
                    resource_type="assessment",
                    resource_id=str(assessment.id),
                    action="import",
                    outcome=AuditOutcome.DENIED,
                    actor=actor,
                    metadata={"reason": "authorization_not_valid"},
                )
                raise ConflictError(
                    "Authorized imports require an approved, currently valid authorization "
                    "record associated with this assessment."
                )
        confirmed_vulnerabilities = any(
            record.confidence == FindingConfidence.CONFIRMED
            and (record.severity != FindingSeverity.INFO or record.cvss_vector is not None)
            for record in payload.records
        )
        if confirmed_vulnerabilities and actor.role != UserRole.ADMIN:
            self._audit(
                event_type="finding_import.denied",
                resource_type="assessment",
                resource_id=str(assessment.id),
                action="import",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"reason": "admin_confirmation_required"},
            )
            raise AuthorizationError(
                "Only administrators may confirm imported vulnerability confidence."
            )
        if any(
            record.confidence == FindingConfidence.CONFIRMED and not record.evidence
            for record in payload.records
        ):
            self._audit(
                event_type="finding_import.denied",
                resource_type="assessment",
                resource_id=str(assessment.id),
                action="import",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"reason": "confirmation_evidence_required"},
            )
            raise ConflictError("Confirmed confidence requires attached evidence metadata.")

        for record in payload.records:
            fingerprint = _fingerprint(record)
            prior_source = self.db.scalar(
                select(FindingSource).where(
                    FindingSource.assessment_id == assessment.id,
                    FindingSource.source_name == payload.source_name,
                    FindingSource.source_record_id == record.source_record_id,
                )
            )
            if prior_source is not None and (
                prior_source.origin != payload.origin or prior_source.fingerprint != fingerprint
            ):
                self._audit(
                    event_type="finding_import.conflict",
                    resource_type="assessment",
                    resource_id=str(assessment.id),
                    action="import",
                    outcome=AuditOutcome.DENIED,
                    actor=actor,
                    metadata={"reason": "source_record_changed"},
                )
                raise ConflictError(
                    "A source record ID was already imported with different identity data."
                )

        batch = FindingImportBatch(
            workspace_id=self.workspace_id,
            assessment_id=assessment.id,
            origin=payload.origin,
            source_name=payload.source_name,
            authorization_id=authorization.id if authorization else None,
            submitted_by=actor.id,
            total_records=len(payload.records),
            created_count=0,
            linked_count=0,
            created_at=datetime.now(UTC),
        )
        self.db.add(batch)
        self.db.flush()

        for record in payload.records:
            fingerprint = _fingerprint(record)
            prior_source = self.db.scalar(
                select(FindingSource).where(
                    FindingSource.assessment_id == assessment.id,
                    FindingSource.source_name == payload.source_name,
                    FindingSource.source_record_id == record.source_record_id,
                )
            )
            if prior_source is not None:
                batch.linked_count += 1
                continue

            existing_source = self.db.scalar(
                select(FindingSource)
                .where(
                    FindingSource.assessment_id == assessment.id,
                    FindingSource.fingerprint == fingerprint,
                    FindingSource.origin == payload.origin,
                )
                .limit(1)
            )
            if existing_source is None:
                finding = Finding(
                    workspace_id=self.workspace_id,
                    assessment_id=assessment.id,
                    target_id=assessment.target_id,
                    title=record.title,
                    category=record.category,
                    severity=record.severity,
                    affected_component=record.affected_component,
                    check_id=record.check_id,
                    check_version=record.check_version,
                    affected_url=record.affected_url,
                    observed_at=record.observed_at,
                    description=record.description,
                    remediation_guidance=record.remediation_guidance,
                    created_by=actor.id,
                    origin=(
                        FindingOrigin.AUTHORIZED_IMPORT
                        if payload.origin == FindingImportOrigin.AUTHORIZED_IMPORT
                        else FindingOrigin.SYNTHETIC_FIXTURE
                    ),
                    execution_mode=(
                        "authorized_architecture"
                        if payload.origin == FindingImportOrigin.AUTHORIZED_IMPORT
                        else "synthetic"
                    ),
                )
                self.db.add(finding)
                self.db.flush()
                batch.created_count += 1
            else:
                finding = self.db.scalar(
                    select(Finding).where(
                        Finding.id == existing_source.finding_id,
                        Finding.workspace_id == self.workspace_id,
                    )
                ) if self.workspace_id is not None else None
                if finding is None:
                    raise ConflictError("A finding source references a missing finding.")
                batch.linked_count += 1

            source = FindingSource(
                workspace_id=self.workspace_id,
                finding_id=finding.id,
                assessment_id=assessment.id,
                batch_id=batch.id,
                source_name=payload.source_name,
                source_record_id=record.source_record_id,
                origin=payload.origin,
                fingerprint=fingerprint,
                normalization_version=1,
            )
            self.db.add(source)
            self.db.flush()
            for evidence_record in record.evidence:
                existing_evidence = self.db.scalar(
                    select(FindingEvidence).where(
                        FindingEvidence.finding_id == finding.id,
                        FindingEvidence.evidence_reference == evidence_record.evidence_reference,
                    )
                )
                evidence_origin = payload.origin.value
                if existing_evidence is not None:
                    same_metadata = (
                        existing_evidence.evidence_type == evidence_record.evidence_type
                        and existing_evidence.description == evidence_record.description
                        and existing_evidence.provenance == payload.source_name
                        and existing_evidence.origin == evidence_origin
                    )
                    if not same_metadata:
                        raise ConflictError(
                            "An evidence reference already exists with different metadata."
                        )
                    continue
                integrity_hash = (
                    compute_canonical_integrity_hash(
                        evidence_reference=evidence_record.evidence_reference,
                        evidence_type=evidence_record.evidence_type,
                        description=evidence_record.description,
                        provenance=payload.source_name,
                        origin=payload.origin.value,
                        execution_mode=(
                            "authorized_architecture"
                            if payload.origin == FindingImportOrigin.AUTHORIZED_IMPORT
                            else "synthetic"
                        ),
                    )
                    if evidence_record.generate_integrity_hash
                    else None
                )
                self.db.add(
                    FindingEvidence(
                        workspace_id=self.workspace_id,
                        finding_id=finding.id,
                        evidence_reference=evidence_record.evidence_reference,
                        evidence_type=evidence_record.evidence_type,
                        description=evidence_record.description,
                        provenance=payload.source_name,
                        origin=evidence_origin,
                        check_id=evidence_record.check_id,
                        check_version=evidence_record.check_version,
                        affected_url=evidence_record.affected_url,
                        observed_at=evidence_record.observed_at,
                        execution_mode=(
                            "authorized_architecture"
                            if payload.origin == FindingImportOrigin.AUTHORIZED_IMPORT
                            else "synthetic"
                        ),
                        integrity_hash=integrity_hash,
                        created_by=actor.id,
                    )
                )
                self.db.flush()
            score_vector = record.cvss_vector or default_cvss31_vector_for_severity(record.severity)
            self._create_score(
                finding_id=finding.id,
                vector=score_vector,
                confidence=record.confidence,
                confidence_basis=record.confidence_basis,
                actor=actor,
                calculator_version=AUTOMATED_CALCULATOR_VERSION,
                finding=finding,
            )

        self.db.flush()
        self._audit(
            event_type="finding_import.completed",
            resource_type="finding_import_batch",
            resource_id=str(batch.id),
            action="import",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "assessment_id": str(assessment.id),
                "origin": payload.origin.value,
                "total_records": batch.total_records,
                "created_count": batch.created_count,
                "linked_count": batch.linked_count,
            },
        )
        self.db.refresh(batch)
        return batch

    def get_import_batch(self, batch_id: UUID) -> FindingImportBatch:
        item = self.db.scalar(
            select(FindingImportBatch).where(
                FindingImportBatch.id == batch_id,
                FindingImportBatch.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if item is None:
            raise NotFoundError("Finding import batch not found.")
        return item

    def list_sources(self, finding_id: UUID) -> list[FindingSource]:
        finding = self.db.scalar(
            select(Finding).where(
                Finding.id == finding_id,
                Finding.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if finding is None:
            raise NotFoundError("Finding not found.")
        return list(
            self.db.scalars(
                select(FindingSource)
                .where(FindingSource.finding_id == finding_id)
                .order_by(FindingSource.created_at.asc())
            ).all()
        )

    def _create_score(
        self,
        *,
        finding_id: UUID,
        vector: str,
        confidence: FindingConfidence,
        confidence_basis: str,
        actor: User,
        calculator_version: str = MANUAL_CALCULATOR_VERSION,
        finding: Finding | None = None,
    ) -> FindingScoreAssessment:
        canonical, score, severity = calculate_cvss31_base_score(vector)
        item = FindingScoreAssessment(
            workspace_id=self.workspace_id,
            finding_id=finding_id,
            vector=canonical,
            cvss_version="3.1",
            cvss_score=score,
            cvss_severity=severity,
            confidence=confidence,
            confidence_basis=confidence_basis,
            calculated_by=actor.id,
            calculator_version=calculator_version,
        )
        self.db.add(item)
        if finding is not None:
            finding.risk_score = Decimal(str(score))
            finding.risk_priority = _risk_priority_from_cvss_score(score)
        self.db.flush()
        return item

    def create_score(
        self, finding_id: UUID, payload: FindingScoreCreate, actor: User
    ) -> FindingScoreAssessment:
        finding = self.db.scalar(
            select(Finding).where(
                Finding.id == finding_id,
                Finding.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if finding is None:
            raise NotFoundError("Finding not found.")
        if payload.confidence == FindingConfidence.CONFIRMED and actor.role != UserRole.ADMIN:
            self._audit(
                event_type="finding.score_confirmation_denied",
                resource_type="finding",
                resource_id=str(finding_id),
                action="score",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"reason": "admin_confirmation_required"},
            )
            raise AuthorizationError("Only administrators may confirm finding confidence.")
        if payload.confidence == FindingConfidence.CONFIRMED:
            has_evidence = self.db.scalar(
                select(FindingEvidence.id).where(FindingEvidence.finding_id == finding_id).limit(1)
            )
            if has_evidence is None:
                self._audit(
                    event_type="finding.score_confirmation_denied",
                    resource_type="finding",
                    resource_id=str(finding_id),
                    action="score",
                    outcome=AuditOutcome.DENIED,
                    actor=actor,
                    metadata={"reason": "evidence_required"},
                )
                raise ConflictError("Confirmed confidence requires attached evidence metadata.")
        item = self._create_score(
            finding_id=finding_id,
            vector=payload.vector,
            confidence=payload.confidence,
            confidence_basis=payload.confidence_basis,
            actor=actor,
            calculator_version=MANUAL_CALCULATOR_VERSION,
            finding=finding,
        )
        self._audit(
            event_type="finding.score_assessed",
            resource_type="finding_score_assessment",
            resource_id=str(item.id),
            action="create",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "finding_id": str(finding_id),
                "cvss_version": item.cvss_version,
                "cvss_score": item.cvss_score,
                "confidence": item.confidence.value,
            },
        )
        self.db.refresh(item)
        return item

    def list_scores(self, finding_id: UUID) -> list[FindingScoreAssessment]:
        finding = self.db.scalar(
            select(Finding).where(
                Finding.id == finding_id,
                Finding.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if finding is None:
            raise NotFoundError("Finding not found.")
        return list(
            self.db.scalars(
                select(FindingScoreAssessment)
                .where(
                    FindingScoreAssessment.finding_id == finding_id,
                    FindingScoreAssessment.workspace_id == self.workspace_id,
                )
                .order_by(FindingScoreAssessment.created_at.desc())
            ).all()
        )

    def create_intelligence_run(self, finding_id: UUID, actor: User) -> FindingIntelligenceRun:
        if self.provider is None:
            raise ServiceUnavailableError("No production advisory provider is configured.")
        finding = self.db.scalar(
            select(Finding).where(
                Finding.id == finding_id,
                Finding.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if finding is None:
            raise NotFoundError("Finding not found.")
        safe_input = {
            "category": sanitize_string(finding.category, max_length=100),
            "severity": finding.severity.value,
            "remediation_guidance": sanitize_string(finding.remediation_guidance, max_length=1000),
        }
        encoded = json.dumps(safe_input, sort_keys=True, separators=(",", ":"))
        fingerprint = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        result = self.provider.analyze(
            category=safe_input["category"],
            severity=safe_input["severity"],
            remediation=safe_input["remediation_guidance"],
        )
        run = FindingIntelligenceRun(
            workspace_id=finding.workspace_id,
            finding_id=finding_id,
            provider=self.provider.name,
            status=IntelligenceRunStatus.COMPLETED,
            input_fingerprint=fingerprint,
            result=result,
            is_advisory=True,
        )
        self.db.add(run)
        self.db.flush()
        self._audit(
            event_type="finding.intelligence_advisory_created",
            resource_type="finding_intelligence_run",
            resource_id=str(run.id),
            action="analyze",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"finding_id": str(finding_id), "provider": run.provider},
        )
        self.db.refresh(run)
        return run

    def create_gemini_assistance(self, finding_id: UUID, actor: User) -> FindingIntelligenceRun:
        if self.gemini is None:
            raise ServiceUnavailableError("Gemini assistance is unavailable.")
        finding = self.db.scalar(
            select(Finding).where(
                Finding.id == finding_id,
                Finding.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if finding is None:
            raise NotFoundError("Finding not found.")
        assessment = self.db.scalar(
            select(Assessment).where(
                Assessment.id == finding.assessment_id,
                Assessment.workspace_id == finding.workspace_id,
            )
        )
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        evidence = list(
            self.db.scalars(
                select(FindingEvidence)
                .where(
                    FindingEvidence.finding_id == finding_id,
                    FindingEvidence.workspace_id == finding.workspace_id,
                )
                .order_by(FindingEvidence.created_at)
                .limit(10)
            ).all()
        )
        score = self.db.scalar(
            select(FindingScoreAssessment)
            .where(
                FindingScoreAssessment.finding_id == finding_id,
                FindingScoreAssessment.workspace_id == finding.workspace_id,
            )
            .order_by(FindingScoreAssessment.created_at.desc())
            .limit(1)
        )
        source_data = {
            "workspace_id": str(finding.workspace_id),
            "finding": {
                "title": sanitize_string(finding.title, max_length=200),
                "category": sanitize_string(finding.category, max_length=100),
                "affected_component": sanitize_string(finding.affected_component, max_length=255),
                "severity": finding.severity.value,
                "description": sanitize_string(finding.description, max_length=2000),
                "remediation_guidance": sanitize_string(
                    finding.remediation_guidance, max_length=2000
                ),
                "risk_score": float(finding.risk_score) if finding.risk_score is not None else None,
            },
            "cvss": (
                {
                    "version": score.cvss_version,
                    "vector": score.vector,
                    "score": score.cvss_score,
                    "severity": score.cvss_severity,
                    "confidence": score.confidence.value,
                }
                if score is not None
                else None
            ),
            "assessment": (
                {
                    "name": sanitize_string(assessment.name, max_length=150),
                    "type": assessment.assessment_type.value,
                    "status": assessment.status.value,
                }
                if assessment is not None
                else None
            ),
            "verified_evidence": [
                {
                    "reference": sanitize_string(
                        item.evidence_reference,
                        max_length=64,
                    ),
                    "type": item.evidence_type.value,
                    "description": sanitize_string(item.description, max_length=500),
                }
                for item in evidence
            ],
        }
        encoded = json.dumps(source_data, sort_keys=True, separators=(",", ":"))
        fingerprint = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        try:
            result = self.gemini.generate(source_data)
            provider_name = self.gemini.name
        except GeminiServiceError:
            if self.provider is None:
                raise
            local = self.provider.analyze(
                category=sanitize_string(finding.category, max_length=100),
                severity=finding.severity.value,
                remediation=sanitize_string(finding.remediation_guidance, max_length=2000),
            )
            result = {
                "provider": self.provider.name,
                "status": "completed",
                "is_advisory": True,
                "source_records": source_data,
                "explanation_notice": (
                    "Deterministic local fallback; no external provider was used."
                ),
                **local,
            }
            provider_name = self.provider.name
        run = FindingIntelligenceRun(
            workspace_id=finding.workspace_id,
            finding_id=finding_id,
            provider=provider_name,
            status=IntelligenceRunStatus.COMPLETED,
            input_fingerprint=fingerprint,
            result=result,
            is_advisory=True,
        )
        self.db.add(run)
        self.db.flush()
        self._audit(
            event_type="finding.gemini_assistance_created",
            resource_type="finding_intelligence_run",
            resource_id=str(run.id),
            action="analyze",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"finding_id": str(finding_id), "provider": provider_name},
        )
        self.db.refresh(run)
        return run

    def create_gemini_assessment_summary(
        self, assessment_id: UUID, actor: User
    ) -> dict[str, object]:
        if self.gemini is None:
            raise ServiceUnavailableError("Gemini assessment summaries are unavailable.")
        assessment = self.db.scalar(
            select(Assessment).where(
                Assessment.id == assessment_id,
                Assessment.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if assessment is None:
            raise NotFoundError("Assessment not found.")
        finding_count = self.db.scalar(
            select(func.count()).select_from(Finding).where(
                Finding.assessment_id == assessment_id,
                Finding.workspace_id == self.workspace_id,
            )
        ) or 0
        if finding_count > 50:
            raise ConflictError(
                "Gemini assessment summaries support up to 50 findings; "
                "use finding-level assistance."
            )
        findings = list(
            self.db.scalars(
                select(Finding)
                .where(
                    Finding.assessment_id == assessment_id,
                    Finding.workspace_id == self.workspace_id,
                )
                .order_by(Finding.created_at)
            ).all()
        )
        scores_by_finding: dict[UUID, FindingScoreAssessment] = {}
        if findings:
            scores = self.db.scalars(
                select(FindingScoreAssessment)
                .where(
                    FindingScoreAssessment.finding_id.in_([item.id for item in findings]),
                    FindingScoreAssessment.workspace_id == self.workspace_id,
                )
                .order_by(FindingScoreAssessment.created_at)
            ).all()
            scores_by_finding = {score.finding_id: score for score in scores}
        source_data = {
            "workspace_id": str(assessment.workspace_id),
            "assessment": {
                "name": sanitize_string(assessment.name, max_length=150),
                "type": assessment.assessment_type.value,
                "status": assessment.status.value,
                "description": sanitize_string(assessment.description or "", max_length=1000),
            },
            "finding_count": finding_count,
            "findings": [
                {
                    "title": sanitize_string(item.title, max_length=200),
                    "category": sanitize_string(item.category, max_length=100),
                    "severity": item.severity.value,
                    "description": sanitize_string(item.description, max_length=1000),
                    "remediation_guidance": sanitize_string(
                        item.remediation_guidance, max_length=1000
                    ),
                    "risk_score": float(item.risk_score) if item.risk_score is not None else None,
                    "cvss": (
                        {
                            "version": scores_by_finding[item.id].cvss_version,
                            "vector": scores_by_finding[item.id].vector,
                            "score": scores_by_finding[item.id].cvss_score,
                            "severity": scores_by_finding[item.id].cvss_severity,
                            "confidence": scores_by_finding[item.id].confidence.value,
                        }
                        if item.id in scores_by_finding
                        else None
                    ),
                }
                for item in findings
            ],
        }
        try:
            result = self.gemini.generate(source_data)
            provider_name = self.gemini.name
        except GeminiServiceError:
            if self.provider is None:
                raise
            finding_summaries = [
                (
                    f"{item.severity.value} {item.category}: "
                    f"{sanitize_string(item.title, max_length=200)}"
                )
                for item in findings
            ]
            result = {
                "provider": self.provider.name,
                "status": "completed",
                "is_advisory": True,
                "source_records": source_data,
                "explanation_notice": (
                    "Deterministic local fallback; no external provider was used."
                ),
                "summary": (
                    f"Assessment has {finding_count} recorded finding(s): "
                    + "; ".join(finding_summaries[:10])
                    if finding_summaries
                    else f"Assessment has {finding_count} recorded findings."
                ),
                "explanation": (
                    "This summary is derived only from stored assessment "
                    "and finding records."
                ),
                "suggested_remediation": (
                    "Review the highest-risk findings and verify evidence "
                    "through authorized human review."
                ),
                "severity_explanation": (
                    "Severity values are copied from the source finding records."
                ),
                "assessment_summary": (
                    f"Recorded assessment summary for {finding_count} finding(s)."
                ),
            }
            provider_name = self.provider.name
        response = {
            "workspace_id": str(assessment.workspace_id),
            "provider": provider_name,
            "status": "completed",
            "is_advisory": True,
            "assessment_id": str(assessment_id),
            "finding_count": finding_count,
            **result,
        }
        self._audit(
            event_type="assessment.gemini_summary_created",
            resource_type="assessment",
            resource_id=str(assessment_id),
            action="summarize",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"provider": provider_name, "finding_count": finding_count},
        )
        return response

    def list_intelligence_runs(self, finding_id: UUID) -> list[FindingIntelligenceRun]:
        finding = self.db.scalar(
            select(Finding).where(
                Finding.id == finding_id,
                Finding.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if finding is None:
            raise NotFoundError("Finding not found.")
        return list(
            self.db.scalars(
                select(FindingIntelligenceRun)
                .where(
                    FindingIntelligenceRun.finding_id == finding_id,
                    FindingIntelligenceRun.workspace_id == self.workspace_id,
                )
                .order_by(FindingIntelligenceRun.created_at.desc())
            ).all()
        )

    def get_intelligence_run(self, run_id: UUID) -> FindingIntelligenceRun:
        item = self.db.scalar(
            select(FindingIntelligenceRun).where(
                FindingIntelligenceRun.id == run_id,
                FindingIntelligenceRun.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if item is None:
            raise NotFoundError("Intelligence run not found.")
        return item

    def create_review_item(
        self, finding_id: UUID, payload: ReviewItemCreate, actor: User
    ) -> FindingReviewItem:
        finding = self.db.scalar(
            select(Finding).where(
                Finding.id == finding_id,
                Finding.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if finding is None:
            raise NotFoundError("Finding not found.")
        if payload.intelligence_run_id is not None:
            run = self.db.scalar(
                select(FindingIntelligenceRun).where(
                    FindingIntelligenceRun.id == payload.intelligence_run_id,
                    FindingIntelligenceRun.workspace_id == self.workspace_id,
                )
            ) if self.workspace_id is not None else None
            if run is None or run.finding_id != finding_id:
                raise NotFoundError("Advisory run not found for this finding.")
        item = FindingReviewItem(
            workspace_id=finding.workspace_id,
            finding_id=finding_id,
            intelligence_run_id=payload.intelligence_run_id,
            recommendation_type=payload.recommendation_type,
            summary=payload.summary,
            status=ReviewItemStatus.PENDING,
            submitted_by=actor.id,
        )
        self.db.add(item)
        self.db.flush()
        self._audit(
            event_type="finding.review_item_created",
            resource_type="finding_review_item",
            resource_id=str(item.id),
            action="create",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "finding_id": str(finding_id),
                "recommendation_type": item.recommendation_type.value,
            },
        )
        self.db.refresh(item)
        return item

    def list_review_items(
        self, *, status_filter: ReviewItemStatus | None, limit: int, offset: int
    ) -> tuple[list[FindingReviewItem], int]:
        stmt = select(FindingReviewItem).where(
            FindingReviewItem.workspace_id == self.workspace_id
        )
        if status_filter is not None:
            stmt = stmt.where(FindingReviewItem.status == status_filter)
        total_stmt = select(func.count()).select_from(FindingReviewItem).where(
            FindingReviewItem.workspace_id == self.workspace_id
        )
        if status_filter is not None:
            total_stmt = total_stmt.where(FindingReviewItem.status == status_filter)
        total = int(self.db.scalar(total_stmt) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(FindingReviewItem.created_at.desc()).limit(limit).offset(offset)
            ).all()
        )
        return items, total

    def get_review_item(self, item_id: UUID) -> FindingReviewItem:
        item = self.db.scalar(
            select(FindingReviewItem).where(
                FindingReviewItem.id == item_id,
                FindingReviewItem.workspace_id == self.workspace_id,
            )
        ) if self.workspace_id is not None else None
        if item is None:
            raise NotFoundError("Review item not found.")
        return item

    def decide_review_item(
        self, item_id: UUID, payload: ReviewItemDecision, actor: User
    ) -> FindingReviewItem:
        item = self.get_review_item(item_id)
        if item.status != ReviewItemStatus.PENDING:
            raise ConflictError("Only pending review items can be decided.")
        if item.submitted_by == actor.id:
            self._audit(
                event_type="finding.review_self_approval_denied",
                resource_type="finding_review_item",
                resource_id=str(item.id),
                action="decide",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"finding_id": str(item.finding_id)},
            )
            raise AuthorizationError("Submitters cannot review their own recommendation.")
        item.status = (
            ReviewItemStatus.APPROVED
            if payload.decision == "approve"
            else ReviewItemStatus.REJECTED
        )
        item.reviewed_by = actor.id
        item.reviewed_at = datetime.now(UTC)
        item.decision_rationale = payload.rationale
        self.db.flush()
        self._audit(
            event_type="finding.review_decided",
            resource_type="finding_review_item",
            resource_id=str(item.id),
            action=payload.decision,
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"finding_id": str(item.finding_id), "status": item.status.value},
        )
        self.db.refresh(item)
        return item
