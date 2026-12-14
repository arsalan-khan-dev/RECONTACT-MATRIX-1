"""Business logic for synthetic FindingEvidence metadata management."""

import hashlib
import json
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.assessment import AssessmentStatus
from app.models.audit_log import AuditOutcome
from app.models.finding_evidence import EvidenceType, FindingEvidence
from app.models.user import User
from app.repositories.evidence_repository import EvidenceRepository
from app.repositories.finding_repository import FindingRepository
from app.schemas.evidence import EvidenceCreate, EvidenceUpdate
from app.services.audit_service import AuditService


def compute_canonical_integrity_hash(
    *,
    evidence_reference: str,
    evidence_type: EvidenceType,
    description: str,
    provenance: str,
    origin: str | None = None,
    execution_mode: str = "synthetic",
) -> str:
    """Hash canonical metadata; preserve the Phase 3 shape for synthetic records."""
    metadata = {
        "evidence_reference": evidence_reference,
        "evidence_type": evidence_type.value,
        "description": description,
        "provenance": provenance,
    }
    if origin is not None:
        metadata["origin"] = origin
    if execution_mode != "synthetic":
        metadata["execution_mode"] = execution_mode
    canonical = json.dumps(metadata, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class EvidenceService:
    """Manages inert, sanitized synthetic evidence metadata linked to findings."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.findings = FindingRepository(db)
        self.evidence = EvidenceRepository(db)
        self.audit = audit_service or AuditService(db)

    def _ensure_parent_mutable(self, status: AssessmentStatus) -> None:
        if status in (AssessmentStatus.COMPLETED, AssessmentStatus.CANCELLED):
            raise ConflictError(f"Cannot modify evidence on a {status.value} assessment.")

    def get_evidence(self, evidence_id: UUID) -> FindingEvidence:
        """Fetch an evidence record or raise NotFoundError."""
        item = self.evidence.get_by_id(
            evidence_id,
            workspace_id=self.workspace_id,
        )
        if item is None:
            raise NotFoundError("Evidence metadata record not found.")
        return item

    def create_evidence(
        self, finding_id: UUID, payload: EvidenceCreate, actor: User
    ) -> FindingEvidence:
        """Attach sanitized synthetic evidence metadata to a finding."""
        finding = self.findings.get_by_id(
            finding_id,
            workspace_id=self.workspace_id,
        )
        if finding is None:
            raise NotFoundError("Finding not found.")
        self._ensure_parent_mutable(finding.assessment.status)
        if finding.execution_mode != "synthetic":
            raise ConflictError(
                "Evidence for executed or imported findings must be recorded "
                "with its source result."
            )

        if (
            self.evidence.get_by_finding_and_ref(
                finding_id,
                payload.evidence_reference,
                workspace_id=self.workspace_id,
            )
            is not None
        ):
            raise ConflictError(
                "An evidence record with this reference already exists for this finding."
            )

        integrity_hash = (
            compute_canonical_integrity_hash(
                evidence_reference=payload.evidence_reference,
                evidence_type=payload.evidence_type,
                description=payload.description,
                provenance=payload.provenance,
            )
            if payload.generate_integrity_hash
            else None
        )

        try:
            with self.db.begin_nested():
                item = self.evidence.create(
                    workspace_id=self.workspace_id,
                    finding_id=finding.id,
                    evidence_reference=payload.evidence_reference,
                    evidence_type=payload.evidence_type,
                    description=payload.description,
                    provenance=payload.provenance,
                    integrity_hash=integrity_hash,
                    created_by=actor.id,
                )
        except IntegrityError as exc:
            if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) == (
                "uq_finding_evidence_ref"
            ):
                raise ConflictError(
                    "An evidence record with this reference already exists for this finding."
                ) from exc
            raise
        self.audit.record_event(
            event_type="evidence.created",
            resource_type="finding_evidence",
            resource_id=str(item.id),
            action="create",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "finding_id": str(finding.id),
                "evidence_type": item.evidence_type.value,
            },
            strict=True,
        )
        self.db.refresh(item)
        return item

    def update_evidence(
        self, evidence_id: UUID, payload: EvidenceUpdate, actor: User
    ) -> FindingEvidence:
        """Update synthetic evidence metadata and refresh its canonical integrity hash."""
        item = self.get_evidence(evidence_id)
        self._ensure_parent_mutable(item.finding.assessment.status)
        if item.execution_mode != "synthetic":
            raise ConflictError("Execution evidence is immutable after result persistence.")

        updated_fields: list[str] = []
        for field_name in ("evidence_type", "description", "provenance"):
            new_val = getattr(payload, field_name)
            if new_val is not None:
                setattr(item, field_name, new_val)
                updated_fields.append(field_name)

        if item.integrity_hash is not None and updated_fields:
            hash_origin = "authorized_import" if item.origin == "authorized_import" else None
            item.integrity_hash = compute_canonical_integrity_hash(
                evidence_reference=item.evidence_reference,
                evidence_type=item.evidence_type,
                description=item.description,
                provenance=item.provenance,
                origin=hash_origin,
            )

        self.evidence.save(item)
        self.audit.record_event(
            event_type="evidence.updated",
            resource_type="finding_evidence",
            resource_id=str(item.id),
            action="update",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"finding_id": str(item.finding_id), "updated_fields": updated_fields},
            strict=True,
        )
        self.db.refresh(item)
        return item

    def delete_evidence(self, evidence_id: UUID, actor: User) -> None:
        """Delete a synthetic evidence metadata record."""
        item = self.get_evidence(evidence_id)
        self._ensure_parent_mutable(item.finding.assessment.status)
        if item.execution_mode != "synthetic":
            raise ConflictError("Execution evidence is immutable after result persistence.")

        finding_id = str(item.finding_id)
        self.evidence.delete(item)
        self.audit.record_event(
            event_type="evidence.deleted",
            resource_type="finding_evidence",
            resource_id=str(evidence_id),
            action="delete",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={"finding_id": finding_id},
            strict=True,
        )
